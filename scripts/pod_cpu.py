"""Checkpoint a bounded, closed Vesper RV64 word computation at an instruction."""
from dataclasses import dataclass
from functools import lru_cache
from struct import Struct
import sys

from blake3 import blake3

from atelier_machine import inspect_revision
from chronicle import ADDRESS, Op, Record
import local_library
from pod_ledger import Rejected
from pod_transport import PAGE

HEADER = Struct("<4sI32s32s")
REGISTERS = Struct("<38Q")
ENTRY = 0x400080
TOP = 0x800000
MAX_CODE = 15*PAGE - HEADER.size
MORE, EXIT, TRAP = 1, 2, 3


@lru_cache(maxsize=1)
def engine():
    return local_library.load("pod/cpu", "podcpu", {
        "resume": ("bytes", "word_buffer", "u64"),
    })


def invalid_if(bad):
    if bad:
        raise Rejected("invalid or unsupported RV64 task")


@dataclass(frozen=True, slots=True)
class Frame:
    pc: int
    ticks: int
    status: int
    exit: int
    word: int | None
    registers: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Task:
    """Untrusted task data. Only the Vesper interpreter may evaluate it."""
    code: bytes
    source: bytes
    context: bytes

    @classmethod
    def compile(cls, source):
        view = inspect_revision(source, "rv64")
        invalid_if(not view.lines or view.lines[0].address != ENTRY)
        code = b"".join(bytes.fromhex(line.encoding) for line in view.lines)
        return cls.new(code, bytes.fromhex(view.source))

    @classmethod
    def new(cls, code, source):
        blank = bytearray(PAGE)
        REGISTERS.pack_into(blank, 0, ENTRY, 0, MORE, 0, 0, 0, 0, 0, TOP, *([0]*29))
        return cls(code, source, bytes(blank))

    def __post_init__(self):
        invalid_if(sys.byteorder != "little" or type(self.code) is not bytes
                   or not 0 < len(self.code) <= MAX_CODE or len(self.code) % 4
                   or type(self.source) is not bytes or len(self.source) != 32
                   or type(self.context) is not bytes or len(self.context) != PAGE)
        _, _, status, exit_code, present, word, zero, *_ = REGISTERS.unpack_from(self.context)
        invalid_if(status not in (MORE, EXIT, TRAP) or zero or present > 1
                   or (not present and word) or exit_code > 255 or (status != EXIT and exit_code))

    def frame(self):
        pc, ticks, status, result, written, word, *regs = REGISTERS.unpack_from(self.context)
        return Frame(pc, ticks, status, result, word if written else None, tuple(regs))

    def encode(self):
        raw = HEADER.pack(b"NRT1", len(self.code), self.source, blake3(self.code).digest())+self.code
        return raw + bytes(-len(raw) % PAGE) + self.context

    @classmethod
    def restore(cls, data):
        invalid_if(type(data) is not bytes or not 2*PAGE <= len(data) <= 16*PAGE or len(data)%PAGE)
        tag, n, source, expected = HEADER.unpack_from(data)
        end = HEADER.size+n
        invalid_if(tag != b"NRT1" or not len(data)-2*PAGE < end <= len(data)-PAGE
                   or any(data[end:-PAGE]))
        code = data[HEADER.size:end]
        invalid_if(blake3(code).digest() != expected)
        return cls(code, source, data[-PAGE:])

    def resume(self, budget):
        invalid_if(type(budget) is not int or not 1 <= budget <= 65536)
        ctx = bytearray(self.context)
        status = engine().call("resume", self.code, ctx, budget)
        invalid_if(status not in (MORE, EXIT, TRAP))
        next_task = Task(self.code, self.source, bytes(ctx))
        invalid_if(next_task.frame().status != status)
        return next_task

    def chronicle(self, source, node, budget):
        """Record one contiguous update per step for atomic reverse stepping."""
        invalid_if(type(source) is not bytes or blake3(source).digest() != self.source
                   or type(node) is not int or not 1 <= node <= 8
                   or type(budget) is not int or not 1 <= budget <= 1024)
        log = Record(source)
        current = self
        log.call(Op.WRITE, node, 0, ADDRESS.pack(0)+current.context, bytes)
        for _ in range(budget):
            # No source line table in a sealed executable. Use site zero,
            # the PC lives in word zero of the historical register file.
            following = current.resume(1)
            changes = [i for i in range(0, PAGE, 8)
                       if current.context[i:i+8] != following.context[i:i+8]]
            first, end = changes[0], changes[-1]+8
            log.call(Op.WRITE, node, 0, ADDRESS.pack(first)+following.context[first:end], bytes)
            if following.frame().status == TRAP:
                log.call(Op.ASSERT, node, 0, b"\0RV64 step", bytes)
            current = following
            if current.frame().status != MORE:
                break
        return current, log.seal()


def advance(pod, lease, budget):
    # save compares the full execution lease again. A concurrent move or
    # revocation cannot publish a stale continuation.
    task = Task.restore(pod.load(lease)).resume(budget)
    return pod.save(lease, task.encode()), task.frame()
