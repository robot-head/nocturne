"""A closed numeric Vesh worker with independent Conduit data and control sockets."""
from contextlib import ExitStack
import socket
import struct
import subprocess
import sys
from threading import Thread

from conduit import DIAG, Operation, ROOT, Session, TABLE, viewport
from conduit_ipc import Receiver, Sender, packet, pair, require, send_packet
from prism_columns import Batch, Layout, identifier
from prism_schema import CliDiag
from prism_stream import encode, plain
from vesh_build import stream_pipeline
from vesh_plan import Compiler
from vesh_runtime import JobControl, Runtime
from wallet import Wallet

START = struct.Struct("<4sIQ")
WORD = struct.Struct("<Q")
MAX_SOURCE = 65536


def check_program(source):
    program = Compiler(Wallet()).compile(source)
    layout = stream_pipeline(program).output
    require(isinstance(layout, Layout) and not layout.text)
    return program, layout


def control_packet(sock, limit):
    with packet(sock, limit) as (data, handles):
        require(not handles)
        return data


def read_word(sock):
    data = control_packet(sock, WORD.size)
    require(len(data) == WORD.size)
    return WORD.unpack(data)[0]


class Stage:
    """GlassTerm side. Start one worker with stdin and no Vesh wallet grants."""
    def __init__(self, source, *, stdin=None, capacity=16, columns=80, rows=24):
        self.source = source.encode() if isinstance(source, str) else source
        require(type(self.source) is bytes and 0 < len(self.source) <= MAX_SOURCE)
        require(type(capacity) is int and 1 <= capacity <= 256)
        self.size = viewport(columns, rows)
        _, self.layout = check_program(self.source)
        self.stdin, self.capacity = stdin, capacity
        self.process = self.frames = self.session = None

    def _reap(self):
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait()

    def _deliver(self, message):
        try:
            send_packet(self.control, WORD.pack(message))
            return read_word(self.control)
        except BaseException:
            self.control.close()
            raise

    def __enter__(self):
        require(self.process is None)
        with ExitStack() as stack:
            data, remote = pair()
            with remote:
                stack.enter_context(data)
                self.frames = stack.enter_context(Receiver(data, layout=self.layout, kinds=(DIAG,)))
                self.control, peer = pair()
                with peer:
                    stack.enter_context(self.control)
                    self.session = Session(deliver=self._deliver)
                    self.process = subprocess.Popen(
                        [sys.executable, ROOT/"scripts/conduit_stage.py", str(remote.fileno()), str(peer.fileno())],
                        stdin=self.stdin, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        pass_fds=(remote.fileno(), peer.fileno()), cwd=ROOT)
                    stack.callback(self._reap)
            # The worker independently checks the script and output schema.
            # The startup packet is the only variable-sized control record.
            self.control.settimeout(180)
            hello = START.pack(b"NCS1", self.capacity, self.layout.schema)
            send_packet(self.control, hello+self.source)
            require(control_packet(self.control, START.size) == hello)
            self.control.settimeout(5)
            self.session.request(Operation.RESIZE, self.size)
            self.stack = stack.pop_all()
        return self

    def __exit__(self, kind, error, trace):
        with self.stack:
            if kind is not None:
                return
            complete = self.frames.finished
            if self.session.flags != 8:
                self.session.request(Operation.CLOSE)
            if not complete:
                self.frames.close()
            else:
                try:
                    status = self.process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    raise OSError("worker did not retire") from None
                require(status in (0, 2))

    def display(self, output, errors):
        """Render typed numeric output from the current process's schema."""
        result = 0
        while True:
            with self.frames.receive() as frame:
                if frame is None:
                    return result
                if frame.descriptor.kind == DIAG:
                    for row in frame.diagnostics():
                        errors.write(encode(row))
                    errors.flush()
                    result = 2
                else:
                    for row in Batch.borrow(self.layout, frame).rows():
                        output.write(encode(row))
                    output.flush()


def serve(sock, session, jobs, data):
    """Control progress is independent of stdin, page credits and the renderer."""
    try:
        while True:
            message = read_word(sock)
            op = Operation((message >> 32) & 255)
            session.request(op, message & 0xffffffff, number=message >> 40)
            if op in (Operation.ATTENTION, Operation.CLOSE):
                jobs.interrupt()
            elif op in (Operation.SUSPEND, Operation.PROMPT):
                jobs.pause(True)
            elif op in (Operation.RESUME, Operation.APPROVE, Operation.DECLINE):
                jobs.pause(False)
            send_packet(sock, WORD.pack(session.receipt))
            if op == Operation.CLOSE:
                return
    except (OSError, ValueError):
        jobs.interrupt()
        try:
            data.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        sock.close()


def worker(data, control):
    from terminal import Input
    request = control_packet(control, START.size+MAX_SOURCE)
    require(len(request) > START.size)
    magic, capacity, schema = START.unpack_from(request)
    require(magic == b"NCS1")
    program, layout = check_program(request[START.size:])
    require(layout.schema == schema)
    session, jobs = Session(), JobControl()
    with Sender(data, capacity) as sender, ExitStack() as stack:
        def emit(stream):
            require(stream.layout == layout)
            for batch in stream.data:
                runtime.foreground.check()
                require(batch.layout == layout)
                if len(batch):
                    page = plain(batch)
                    sender.post(TABLE, bytes(page.data), page.count, schema=layout.schema)

        runtime = stack.enter_context(Runtime(Wallet(), emit, stdin=Input(stack)))
        listener = Thread(target=serve, args=(control, session, jobs, data), daemon=True)
        listener.start()
        send_packet(control, request[:START.size])
        status = 0
        try:
            runtime.execute(program, control=jobs)
        except CliDiag as error:
            code = identifier(error.code.encode()) & 0xffffffff or 1
            sender.post(DIAG, struct.pack("<IIQQQ", code, 1, error.at, 0, 0), 1)
            status = 2
        sender.finish()
        listener.join()
        require(session.flags == 8)
        return status


if __name__ == "__main__":
    with socket.socket(fileno=int(sys.argv[1])) as data, socket.socket(fileno=int(sys.argv[2])) as commands:
        sys.exit(worker(data, commands))
