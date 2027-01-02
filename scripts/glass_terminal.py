"""Conduit client for VesperGlass. The UI thread never runs a Vesh job."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass
from threading import Lock
from typing import TYPE_CHECKING
from unicodedata import category

from conduit import DataLane, Operation, Session, viewport
from glass_table import GlassTerminal
from identity import login
from prism_schema import CliDiag
from prism_services import Services
from vesh_complete import Sample, candidates, lex
from vesh_history import History
from vesh_runtime import JobControl, Runtime
from vesh_syntax import Kind

if TYPE_CHECKING:
    from linux_diag import Source

LINE = 4096
SCROLLBACK = 1024


def printable(text):
    return "".join(c if category(c) not in ("Cc", "Cf", "Cs", "Zl", "Zp") else "�" for c in text)


@dataclass(frozen=True, slots=True)
class Line:
    text: str
    style: str
    # Local prompt codepoint range or a content-bound guest source span.
    source: "tuple[int, int] | Source | None" = None


class Tape:
    def __init__(self):
        self.lock = Lock()
        self.lines = deque(maxlen=SCROLLBACK)
        self.pending = ""
        self.style = "output"
        self.revision = 1

    def clear(self):
        with self.lock:
            self.lines.clear()
            self.pending = ""
            self.revision += 1

    def put(self, text, style):
        with self.lock:
            if self.pending and self.style != style:
                self.lines.append(Line(self.pending, self.style))
                self.pending = ""
            pieces = text.split("\n")
            for i, piece in enumerate(pieces):
                raw = self.pending+printable(piece.expandtabs(4))
                while len(raw) > LINE:
                    self.lines.append(Line(raw[:LINE], style))
                    raw = raw[LINE:]
                if i+1 < len(pieces):
                    self.lines.append(Line(raw, style))
                    self.pending = ""
                else:
                    self.pending = raw
            self.style = style
            self.revision += 1
            return self.lines[-1] if text.endswith("\n") else None

    def link(self, prompt, record, source=None):
        """Bind a checked DIAG1 byte range to the prompt that produced it."""
        with self.lock:
            if (len(self.lines) < 2 or self.lines[-2] is not prompt
                    or prompt.style != "prompt" or self.lines[-1].style != "error"):
                return
            start, end = record["start"], record["end"]
            if source is not None:
                if (start, end) == (source.start, source.end):
                    self.lines[-1] = Line(self.lines[-1].text, "error", source)
                    self.revision += 1
                return
            raw = prompt.text.encode()
            if not 0 <= start < end <= len(raw):
                return
            try:
                span = len(raw[:start].decode()), len(raw[:end].decode())
            except UnicodeDecodeError:
                return
            self.lines[-1] = Line(self.lines[-1].text, "error", span)
            self.revision += 1

    def snapshot(self):
        with self.lock:
            suffix = (Line(self.pending, self.style),) if self.pending else ()
            return self.revision, (*self.lines, *suffix)


class Sink:
    def __init__(self, tape, style):
        self.tape, self.style = tape, style

    def isatty(self):
        return True

    def write(self, data):
        self.tape.put(bytes(data).decode("utf-8", "replace"), self.style)
        return len(data)

    def flush(self):
        pass


class DesktopServices(Services):
    def __init__(self, stack, args, connections):
        super().__init__(stack, args)
        self.connections = connections

    def facts(self):
        return {**super().facts(), **self.connections()}


class Console:
    """Single foreground worker, bounded output and an independent control lane."""
    def __init__(self, wallet, args, *, connections=lambda: {}, greet=True):
        self.tape = Tape()
        self.line = ""
        self.cursor = self.scroll = 0
        self.serial = 1
        self.control = JobControl()
        self.future = None
        self.producer = None
        self.table = None
        self.selection = None
        self._stack = ExitStack()
        with ExitStack() as stack:
            self.session = Session()
            stack.callback(self._close_session)
            lane = stack.enter_context(DataLane())
            self.terminal = GlassTerminal(lane, Sink(self.tape, "output"), Sink(self.tape, "error"))
            stack.callback(self.terminal.clear)
            stack.callback(self.clear_table)
            self.terminal.capture = Sample.capture
            services = DesktopServices(stack, args, connections)
            self.runtime = stack.enter_context(Runtime(wallet, self.terminal, services=services, history=History()))
            self.worker = stack.enter_context(ThreadPoolExecutor(1, thread_name_prefix="conduit"))
            if greet:
                self.terminal.text(login(wallet))
            self._stack = stack.pop_all()

    def clear_table(self):
        if self.table is not None:
            self.table.close()
            self.table = None
            self.serial += 1

    def _close_session(self):
        self.session.request(Operation.CLOSE)

    def resize(self, columns, rows):
        if self.session.dimensions != (columns, rows):
            self.session.request(Operation.RESIZE, viewport(columns, rows))

    @property
    def busy(self):
        return self.future is not None

    def suspend(self):
        if not self.busy or self.future.done() or self.control.interrupted:
            return False
        hold = not self.control.paused
        self.session.request(Operation.SUSPEND if hold else Operation.RESUME)
        self.control.pause(hold)
        self.serial += 1
        return True

    def replace(self, start, end, text):
        if self.busy or self.runtime.exit:
            return False
        if type(text) is not str or text != printable(text):
            raise ValueError("the command line accepts one printable line")
        if not 0 <= start <= end <= len(self.line):
            raise IndexError("invalid input extent")
        line = self.line[:start]+text+self.line[end:]
        if len(line.encode()) > LINE:
            raise ValueError("input exceeds the line quota")
        self.line, self.cursor = line, start+len(text)
        self.serial += 1
        self.scroll = 0
        self.selection = None
        return True

    def insert(self, text):
        return self.replace(self.cursor, self.cursor, text)

    def key(self, key):
        if self.busy or self.runtime.exit:
            return False
        n = self.cursor
        if key in ("home", "end", "left", "right"):
            self.cursor = {"home": 0, "end": len(self.line), "left": max(0, n-1),
                           "right": min(n+1, len(self.line))}[key]
        elif key == "backspace":
            self.replace(max(0, n-1), n, "")
        elif key == "delete":
            self.replace(n, min(n+1, len(self.line)), "")
        elif key == "clear":
            self.clear_table()
            self.tape.clear()
            self.scroll = 0
        elif key == "erase":
            self.replace(0, n, "")
        elif key == "tab":
            prefix = self.line[:n]
            options = candidates(prefix, self.runtime.wallet, self.runtime.bindings)
            if len(options) == 1:
                begin = len(prefix)
                while begin > 0 and prefix[begin-1] not in " \t|>;":
                    begin -= 1
                self.replace(begin, n, options[0])
            elif options:
                self.tape.put("   ".join(options)+"\n", "note")
            elif self.terminal.sample:
                result = self.terminal.sample.predict(prefix, self.runtime.wallet, self.runtime.bindings)
                if result:
                    self.tape.put(f"{result[0]} of {result[1]} sampled rows match\n", "note")
        elif key == "return":
            self.submit()
        else:
            return False
        return True

    def _run(self, line, prompt, spans):
        try:
            self.terminal.checkpoint = lambda: self.runtime.foreground.check()
            try:
                self.runtime.run(line, control=self.control)
            finally:
                self.terminal.checkpoint = None
            return 0
        except CliDiag as err:
            source = getattr(err, "source", None) if spans else None
            width = source.end-source.start if source else spans.get(err.at) if err.command else None
            record = self.terminal.error(err, width=width or 1)
            if width:
                self.tape.link(prompt, record, source)
            return 2

    def submit(self):
        if self.busy or self.runtime.exit:
            raise RuntimeError("foreground unavailable")
        line = self.line
        self.replace(0, len(line), "")
        if not line.strip():
            return
        raw = line.encode()
        try:
            tokens = lex(raw) if len(raw) <= 2048 else None
        except ValueError:
            tokens = None
        visible = tokens is not None and all(k != Kind.SECRET for k, *_ in tokens)
        spans = {a: b-a for _, a, b, _ in tokens} if visible else {}
        self.clear_table()
        prompt = self.tape.put((line if visible else "…")+"\n", "prompt")
        self.producer = line if visible else None
        self.control = JobControl()
        self.future = self.worker.submit(self._run, line, prompt, spans)

    def poll(self, *, wait=False):
        if not self.busy or not (wait or self.future.done()):
            return None
        task, self.future = self.future, None
        try:
            status = task.result()
            if status == 0 and not self.control.interrupted:
                self.table = self.terminal.take()
                if self.table is not None:
                    self.table.command = self.producer
                    self.serial += 1
            return status
        finally:
            self.producer = None
            self.terminal.clear()
            # A pause may race the last checkpoint. Retire the receipt
            # before another command can acquire this session.
            if self.control.paused:
                self.session.request(Operation.RESUME)
                self.control.pause(False)
            self.serial += 1

    def interrupt(self):
        cols, rows = self.session.dimensions
        self.session.request(Operation.ATTENTION)
        # Publish the accepted gesture before waking a suspended job.
        # The worker can issue its final diagnostic immediately on wakeup.
        self.tape.put("^C\n", "note")
        self.control.interrupt()
        self._close_session()
        self.session = Session(cols, rows)
        if not self.busy:
            self.replace(0, len(self.line), "")

    def close(self):
        self.control.interrupt()
        self._stack.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
