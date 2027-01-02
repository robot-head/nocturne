"""Dispatch a checked Vesh plan. No command strings cross this boundary."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
import errno
import os
import re
from threading import Condition, Event, Lock, TIMEOUT_MAX
from time import monotonic_ns

from identity import sysinfo
from oxbow import MAX_FILE
from prism_files import listing, copy_file, remove, undo
from prism_monitor import Observer
from prism_order import order, top
from prism_relation import relate
from prism_scan import scan
from prism_schema import CliDiag, TOOLS
from prism_stream import LIMIT, Stream, concat, diagnostic, encode
from prism_wire import patch
from semisolate import Layer
from vesh_plan import (BYTES, DISPOSITION, LAYER_COMMANDS,
                       WRITE, Compiler, Pair, Pipeline, Spawn, Transaction, gate, narrow)
from vesh_syntax import Kind
from wallet import Right


@contextmanager
def translate(at):
    """Never place user bytes, absolute host paths or handles in a diagnostic."""
    try:
        yield
    except CliDiag:
        raise
    except PermissionError:
        raise CliDiag("E_CAP_DENIED", at, "stage grant or directory permission denied") from None
    except FileNotFoundError:
        raise CliDiag("E_MISSING", at, "entry does not exist") from None
    except FileExistsError:
        raise CliDiag("E_EXISTS", at, "destination already exists") from None
    except (NotADirectoryError, IsADirectoryError):
        raise CliDiag("E_PATH", at, "unexpected entry type") from None
    except OSError as exc:
        if exc.errno == errno.EAGAIN:
            raise CliDiag("E_STALE", at, "parent epoch changed or another layer is live") from None
        if exc.errno == errno.ENOSPC:
            raise CliDiag("E_LIMIT", at, "insufficient space for a staged edit") from None
        raise CliDiag("E_IO", at, "service operation failed") from None
    except (ValueError, OverflowError):
        raise CliDiag("E_INPUT", at, "invalid stage input or stale reference") from None


def project(wallet, mount):
    if not wallet or not wallet._cwd:
        return wallet
    path = []
    while mount is not wallet._cwd.image:
        if not isinstance(mount, Layer):
            raise PermissionError()
        path.append(mount)
        mount = mount._parent_mount
    for item in reversed(path):
        wallet = item.delegate(wallet)
    return wallet


class Stopped(CliDiag):
    """Cancellation leaves a worker through cleanup, never through a data pipe."""


class JobControl:
    """One foreground command and its joined tasks, independent of the data lane."""

    def __init__(self):
        self.changed = Condition()
        self.paused = False
        self.interrupted = False
        self.waiting = 0

    def pause(self, held):
        with self.changed:
            self.paused = held
            self.changed.notify_all()

    def interrupt(self):
        with self.changed:
            self.interrupted = True
            self.paused = False
            self.changed.notify_all()

    def release(self, task, *, retiring=False):
        # A job leaves the foreground only through explicit adoption or
        # retirement. An interrupted group cannot hand off another daemon.
        with self.changed:
            if self.interrupted and not retiring:
                return False
            task.control = None
            self.changed.notify_all()
            return True

    def checkpoint(self, task):
        with self.changed:
            if self.paused:
                self.waiting += 1
                self.changed.notify_all()
                try:
                    while self.paused and task.control is self and not task.cancel.is_set():
                        delay = None
                        if task.deadline:
                            remaining = task.deadline-monotonic_ns()
                            if remaining <= 0:
                                break
                            delay = min(remaining, int(TIMEOUT_MAX)*1_000_000_000)/1_000_000_000
                        self.changed.wait(delay)
                finally:
                    self.waiting -= 1
            if self.interrupted and task.control is self:
                task.cancel.set()


@dataclass(repr=False)
class Task:
    number: int
    offset: int = 0
    deadline: int = 0
    cancel: Event = field(default_factory=Event)
    checkpoints: int = 0
    stack: int = 0
    escrow: int = 0
    cache: int = 0
    status: str = "running"
    control: JobControl | None = None

    def check(self):
        self.checkpoints += 1
        group = self.control
        if group is not None:
            group.checkpoint(self)
        if self.cancel.is_set():
            raise Stopped("E_CANCEL", self.offset, "job cancelled")
        if self.deadline and monotonic_ns() >= self.deadline:
            raise Stopped("E_TIMEOUT", self.offset, "job deadline exceeded")


@dataclass(repr=False)
class Job:
    task: Task
    future: object
    layer: Layer | None


@dataclass(repr=False)
class Run:
    task: Task
    mount: object
    depth: int = 0
    discard: bool = False
    token: int = 0


def guide(name):
    if name:
        return TOOLS[name].usage().encode()
    return ("Prism tools\n"+"".join(f"  {k:12}{v.help}\n" for k, v in TOOLS.items())+
            "  sysinfo     Show this session's wallet and build\n"
            "Use help TOOL for the input schema, flags and required effects.\n").encode()


def narrowed_change(change, prefix):
    def relative(path):
        if path is None:
            return None
        if not path.startswith(prefix+b"/"):
            raise PermissionError()
        return os.fsdecode(path[len(prefix)+1:])
    return dict(slot=change.slot, action=change.action, old=relative(change.old),
                new=relative(change.new), before=change.before, after=change.after)


def evidence(first, second):
    """Restrict speculation to a single writer followed by an independent tree walk."""
    if not isinstance(first, Pipeline) or not isinstance(second, Pipeline):
        return False
    if first.effects != WRITE or second.effects or first.read or second.read:
        return False
    if any(s.name not in ("cp-ref", "xmv", "unlink", "scrub") for s in first.stages):
        return False
    if second.stages[0].name not in ("walk", "lsd") or any(
            s.name not in ("vrel", "vsort", "vtop", "vwire") for s in second.stages[1:]):
        return False
    reader = second.stages[0].wallet._cwd
    for item in (first.io, *(w for s in first.stages for w in (s.wallet, s.destination))):
        if not item:
            continue
        writer = item._cwd
        a, b = writer.path+b"/", reader.path+b"/"
        disjoint = (writer.image is reader.image and not a.startswith(b) and not b.startswith(a))
        if not gate().call("speculate", first.effects, second.effects, writer.inode,
                           reader.inode, int(disjoint)):
            return False
    return True


class Runtime:
    def __init__(self, wallet, send, *, stdin=lambda: b"", shell=True, services=None,
                 history=None, workers=4):
        self.wallet, self.send, self.shell = wallet, send, shell
        self.mount = wallet._cwd.image if wallet._cwd else None
        self.history, self.services = history, services
        self.observer = Observer(wallet.rights) if wallet.rights & (Right.TRACE | Right.SYSSTAT) else None
        self._input, self._read, self._input_lock = stdin, None, Lock()
        self.bindings = None
        self.exit = False
        self.jobs = {}
        self.daemons = []
        self.layers = {}
        self.speculations = 0
        self.serial = 0
        self.foreground = Task(0)
        self.workers = workers
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="vesh")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._reap(set())
        for job in self.daemons:
            self._stop(job)
        self.pool.shutdown(wait=True, cancel_futures=True)
        for layer in reversed(self.layers.values()):
            layer.close()
        self.layers.clear()

    def run(self, text, *, cancel=None, control=None):
        compiler = Compiler(self.wallet, self.bindings)
        try:
            program = compiler.compile(text)
        except CliDiag as exc:
            # Only this phase reports offsets in the submitted command.
            # Later stages can refer to bytes in a file or a data frame.
            exc.command = True
            raise
        if self.history is not None:
            self.history.append(program)
        self.execute(program, cancel=cancel, control=control)
        self.bindings = compiler.bindings

    def execute(self, program, *, cancel=None, control=None):
        program.verify()
        if program.authority != self.wallet:
            raise CliDiag("E_CAP_DENIED", 0, "program belongs to a different wallet")
        self.foreground = Task(0, control=control)
        if cancel is not None:
            self.foreground.cancel = cancel
        try:
            self._block(program.body, self.mount, self.send)
        finally:
            self._reap(set())

    def _stdin(self, check):
        while not self._input_lock.acquire(timeout=0.025):
            check()
        try:
            check()
            if self._read is None:
                self._read = (self._input.read_for(check) if hasattr(self._input, "read_for")
                              else self._input())
            return self._read
        finally:
            self._input_lock.release()

    def _diff(self, key, layer):
        changes = [narrowed_change(c, self.wallet._cwd.path) for c in layer.diff()]
        return Stream.raw(encode(dict(layer=key, changes=changes)))

    def _manage(self, name, args, at):
        key = args["layer"]
        if name == "undo":
            if not re.fullmatch("[0-9]{1,20}", key):
                raise CliDiag("E_FLAG", at, "expected an undo generation")
            generation = undo(self.wallet, int(key))
            return Stream.raw(encode(dict(undone=int(key), generation=generation)))
        layer = self.layers.get(key)
        if layer is None:
            raise CliDiag("E_LAYER", at, "unknown retained layer")
        if name == "diff":
            return self._diff(key, layer)
        if name == "commit":
            value = dict(layer=key, generation=layer.commit(args.get("slots")))
        else:
            layer.close()
            value = dict(discarded=key)
        del self.layers[key]
        return Stream.raw(encode(value))

    def _transaction(self, statement, mount, send):
        keep = statement.preview or statement.parent
        key = statement.name or "preview"
        if keep and (key in self.layers or mount is not self.mount):
            raise CliDiag("E_LAYER", statement.offset, "layer name in use or nested retention")
        if statement.parent:
            mount = self.layers.get(statement.parent)
            if mount is None:
                raise CliDiag("E_LAYER", statement.offset, "unknown parent layer")
        if keep and not mount:
            raise CliDiag("E_CAP_DENIED", statement.offset, "preview requires a directory grant")
        layer = Layer(mount) if mount else None
        outputs = []
        size = 0

        def buffer(stream):
            nonlocal size
            data = stream.freeze(self.foreground.check, LIMIT-size)
            size += (len(data.data) if data.layout == BYTES else
                     sum(len(b.data)+len(b.masks) for b in data.data))
            outputs.append(data)

        try:
            with translate(statement.offset):
                self._block(statement.body, layer, buffer)
                self.foreground.check()
                if keep:
                    report = self._diff(key, layer)
                    self.layers[key] = layer
                    layer = None
                elif layer:
                    layer.commit()
        except CliDiag:
            if layer:
                layer.close()
                layer = None
            if statement.fallback is None:
                raise
            fallback = Transaction(statement.fallback, None, False, None, None, statement.offset)
            self._transaction(fallback, mount, send)
            return
        finally:
            if layer:
                layer.close()
        if keep:
            send(report)
        else:
            for item in outputs:
                send(item)

    def _block(self, statements, mount, send):
        prior = set(self.jobs)
        try:
            index = 0
            while index < len(statements):
                self.foreground.check()
                self._collect_daemons()
                step = statements[index]
                index += 1
                with translate(step.offset):
                    if isinstance(step, Transaction):
                        self._transaction(step, mount, send)
                    elif isinstance(step, Spawn):
                        self._spawn(step, mount)
                    elif (mount and index < len(statements)
                          and evidence(step, statements[index]) and self._speculate()):
                        self._parallel(step, statements[index], mount, send)
                        index += 1
                    else:
                        self._foreground(step, mount, send)
                if self.exit:
                    break
        finally:
            self._reap(prior)

    def _speculate(self):
        # The scheduler can suppress a proven-independent pair. It cannot
        # authorize a pair which failed the disjointness proof above.
        tenant = getattr(self.services, "grafts", None)
        if tenant and self.wallet.rights & Right.GRAFT:
            choice = tenant.choose_live("SchedPolicy", 3, 0, 1)
            if choice is not None:
                return choice.index == 1
        return True

    def _parallel(self, first, second, mount, send):
        self.speculations += 1
        task = Task(0, second.offset, control=self.foreground.control)
        with Layer(mount) as snapshot:
            future = self.pool.submit(self._materialize, second, Run(task, snapshot))
            try:
                self._foreground(first, mount, send)
                result = future.result()
                self.foreground.check()
                send(result)
            finally:
                self._stop(Job(task, future, None))

    def _foreground(self, pipe, mount, send):
        head = pipe.stages[0]
        layer = None
        job = None
        if head.name == "await_job":
            job = self.jobs.pop(head.args["job"])
            layer = job.layer
        if pipe.effects & WRITE and layer is None:
            layer = Layer(mount)
        try:
            # Only an isolated top-level removal can promise a usable undo epoch.
            token = (mount.generation+1 if layer and mount is self.mount and not pipe.write and
                     head.name in ("unlink", "scrub") else 0)
            run = Run(self.foreground, layer or mount, token=token)
            result = self._pipeline(pipe, run, awaiting=job)
            if layer:
                result = result.freeze(self.foreground.check)
                if not run.discard and layer.diff():
                    self.foreground.check()
                    layer.commit()
            send(result)
        finally:
            if job:
                self._stop(job)
            elif layer:
                layer.close()

    def _spawn(self, step, mount):
        layer = Layer(mount) if mount else None
        self.serial += 1
        task = Task(self.serial, step.offset, monotonic_ns()+step.milliseconds*1000000,
                    control=self.foreground.control)
        run = Run(task, layer)
        try:
            future = self.pool.submit(self._materialize, step.pipeline, run)
            self.jobs[step.job] = Job(task, future, layer)
        except BaseException:
            if layer:
                layer.close()
            raise

    def _materialize(self, pipe, run):
        try:
            with translate(pipe.offset):
                output = self._pipeline(pipe, run).freeze(run.task.check)
                run.task.check()
                if run.discard and run.mount and run.mount.diff():
                    raise CliDiag("E_ROLLBACK", pipe.offset, "discarded job edits")
                run.task.status = "completed"
                return output
        except BaseException:
            run.task.status = "stopped" if run.task.cancel.is_set() else "failed"
            raise

    def _stop(self, job):
        job.task.cancel.set()
        if job.task.control is not None:
            job.task.control.release(job.task, retiring=True)
        if not job.future.cancel():
            # Wait for quiescence before releasing a layer. Exceptions are
            # delivered only by the explicit await disposition.
            job.future.exception()
        if job.future.cancelled():
            job.task.status = "stopped"
        if self.observer and job.task.number:
            self.observer.retired.append(job.task)
        if job.layer:
            job.layer.close()

    def _collect_daemons(self):
        # Release stale read snapshots as soon as the supervisor observes
        # completion. Adoption is bounded even across interactive inputs.
        for job in self.daemons.copy():
            if job.future.done():
                self.daemons.remove(job)
                self._stop(job)

    def _reap(self, prior):
        for name in tuple(self.jobs):
            if name not in prior:
                self._stop(self.jobs.pop(name))

    def _dispose(self, stage, awaiting):
        if stage.name == "await_job":
            return awaiting.future.result()
        job = self.jobs.pop(stage.args["job"])
        if stage.name == "cancel_job":
            self._stop(job)
        elif len(self.daemons) >= 64:
            self._stop(job)
            raise CliDiag("E_LIMIT", stage.offset, "service supervisor is full")
        else:
            if job.task.control is not None and not job.task.control.release(job.task):
                self._stop(job)
                raise Stopped("E_CANCEL", stage.offset, "job cancelled")
            self.daemons.append(job)
        return Stream.raw()

    def _fork(self, stage, source, run):
        frozen = source.freeze(run.task.check) if source is not None else None

        def arm(pipe):
            child = Run(run.task, run.mount, run.depth+1)
            return self._pipeline(pipe, child, frozen).freeze(run.task.check, LIMIT//len(stage.arms))

        if run.depth == 0 and self.workers > 1:
            # No recursive pool submissions. Even a single worker can always
            # finish a nested fork, and joins observe source order.
            with ThreadPoolExecutor(max_workers=min(self.workers, len(stage.arms))) as pool:
                outputs = list(pool.map(arm, stage.arms))
        else:
            outputs = [arm(p) for p in stage.arms]
        if isinstance(stage.output, Pair):
            return Stream(stage.output, tuple(s.data for s in outputs))
        return concat(stage.output, outputs)

    def _measure(self, run, name):
        return self.observer.span(run, name) if self.observer else nullcontext()

    def _pipeline(self, pipe, run, incoming=None, awaiting=None):
        check = run.task.check
        check()
        reader = project(pipe.io, run.mount)
        source = Stream.raw(reader.read(pipe.read)) if pipe.read else incoming
        failure = None
        for stage in pipe.stages:
            check()
            if stage.edge == Kind.DIAG:
                if failure is None:
                    try:
                        source.drain(check)
                    except Stopped:
                        raise
                    except CliDiag as exc:
                        failure = exc
                if failure:
                    run.discard = True
                source, failure = diagnostic(failure), None
            elif failure:
                continue
            try:
                with translate(stage.offset):
                    if stage.edge == Kind.LEGACY:
                        source = source.checked_legacy()
                    if source is None and stage.source == BYTES:
                        source = Stream.raw(self._stdin(check))
                    if (source.layout if source else None) != stage.source:
                        raise CliDiag("E_SCHEMA", stage.offset, "unexpected input layout")
                    with self._measure(run, stage.name):
                        source = self._stage(stage, source, run, awaiting)
                    if source.layout != stage.output:
                        raise CliDiag("E_SCHEMA", stage.offset, "unexpected result layout")
            except Stopped as exc:
                if run.task.number:
                    raise
                failure = CliDiag(exc.code, exc.at, exc.message)
            except CliDiag as exc:
                failure = exc
        if failure:
            raise failure
        if pipe.write and not run.discard:
            check()
            old = b""
            if pipe.append:
                try:
                    old = reader.read(pipe.write)
                except FileNotFoundError:
                    pass
            data = source.as_bytes(MAX_FILE-len(old))
            if len(data) > MAX_FILE-len(old):
                raise CliDiag("E_LIMIT", pipe.offset, "file exceeds Oxbow extent bound")
            reader.write(pipe.write, old+bytes(data))
            return Stream.raw()
        return source

    def _stage(self, stage, source, run, awaiting):
        name, args = stage.name, stage.args
        check = run.task.check
        wallet = project(stage.wallet, run.mount)
        if name == "crucible":
            devbox = getattr(self.services, "devbox", None)
            if devbox is None or not wallet or wallet.rights != Right.DEVBOX:
                raise PermissionError()
            from linux_stage import execute
            return execute(devbox, stage, source, run, project(stage.destination, run.mount))
        if name == "cap":
            if self.layers or self.jobs or self.daemons:
                raise CliDiag("E_EFFECT", stage.offset, "settle outstanding layers and jobs first")
            if not self.wallet.rights & Right.ADMIN:
                raise PermissionError()
            self.wallet = narrow(self.wallet, self.bindings, args["rights"], stage.offset)
            if not self.wallet._cwd:
                self.mount = None
            mask = self.wallet.rights & (Right.SYSSTAT | Right.TRACE)
            if not mask:
                self.observer = None
            elif self.observer and not mask & Right.TRACE:
                self.observer.ring = None
            return Stream.raw(encode(dict(rights=int(self.wallet.rights), wallet=self.wallet.badge())))
        if name == "fork":
            return self._fork(stage, source, run)
        if name in DISPOSITION:
            return self._dispose(stage, awaiting)
        if name in LAYER_COMMANDS:
            return self._manage(name, args, stage.offset)
        if name == "exit":
            self.exit = True
            return Stream.raw()
        if name == "help":
            return Stream.raw(guide(args["tool"]))
        if name == "history":
            return Stream.raw(self.history.render() if self.history else b"")
        if name == "sysinfo":
            context = self.services.facts() if self.services else {}
            if not self.wallet.rights & Right.STORE:
                context.pop("packages", None)
            if not self.wallet.rights & Right.GRAFT:
                context.pop("policies", None)
            return Stream.raw(sysinfo(self.wallet, machine=args["json"], shell=self.shell,
                                      tools=TOOLS, **context))
        if name in ("walk", "lsd"):
            depth = 1 if name == "lsd" else args.get("depth", 31)
            return Stream.table(stage.output, listing(wallet, args.get("arg_path"), depth=depth))
        if name in ("cp-ref", "xmv"):
            dst = project(stage.destination, run.mount)
            return Stream.table(stage.output, copy_file(wallet, dst, args, move=name == "xmv"))
        if name in ("unlink", "scrub"):
            rows = remove(wallet, args["arg_name"], scrub=name == "scrub")
            for r in rows:
                r["undo"] = run.token
            return Stream.table(stage.output, rows)
        if name == "archive":
            from prism_archive import archive
            return Stream.raw(archive(wallet, args, source.data if source else b"", check))
        if name == "vwire":
            return source.wire(args)
        if name == "vpatch":
            return Stream.raw(patch(source.data, args))
        if name == "vscan":
            items = scan(source.data, args, checkpoint=check)
        elif name == "vrel":
            items = relate(source.layout, source.data, args, checkpoint=check)
        elif name == "vsort":
            items = order(source.layout, source.data, args["by"],
                          reverse=args.get("reverse", False), checkpoint=check)
        elif name == "vtop":
            items = top(source.layout, source.data, args, checkpoint=check)
        elif self.observer and name in ("ps-cap", "pulse-top", "trace-span"):
            return self.observer.dispatch(self, stage, run)
        elif self.services:
            return self.services.dispatch(self, stage, source, run)
        else:
            raise CliDiag("E_CAP_DENIED", stage.offset, "service is not bound to this session")

        def checked():
            with translate(stage.offset):
                if not self.observer:
                    yield from items
                    return
                while True:
                    with self._measure(run, name+".batch"):
                        ready = next(items, None)
                    if ready is None:
                        return
                    yield ready

        return Stream(stage.output, checked())
