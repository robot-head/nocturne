"""Checked, immutable Wasm admission plan. Validation executes no guest code."""
from dataclasses import dataclass, field
from functools import lru_cache
from struct import unpack_from

from blake3 import blake3
import wasmtime as wasm

import local_library

PAGE = 65536
PAGES = 1024
SLOTS = 4096
MAX_BYTES = 8 << 20
MAX_SEGMENTS = 1024
MAX_FUEL = 16 << 20
HEADER = 10
STRIDE = 5


class Refused(ValueError):
    def __init__(self):
        super().__init__("Wasm outside the sandbox profile")


def require(test):
    if not test:
        raise Refused()


@lru_cache(maxsize=1)
def gate():
    return local_library.load("lumen/sandbox", "sandbox", {
        "plan": ("bytes", "u64", "u64", "word_buffer"),
    })


def engine():
    config = wasm.Config()
    config.wasm_memory64 = False
    config.wasm_multi_memory = False
    config.wasm_threads = False
    config.wasm_tail_call = False
    config.wasm_relaxed_simd = False
    config.wasm_exceptions = False
    config.wasm_gc = False
    config.wasm_function_references = False
    config.parallel_compilation = False
    config.consume_fuel = True
    config.memory_reservation = PAGES*PAGE
    config.max_wasm_stack = 512 << 10
    config.cranelift_nan_canonicalization = True
    return wasm.Engine(config)


@dataclass(frozen=True)
class Limits:
    pages: int = PAGES
    slots: int = SLOTS
    fuel: int = 1 << 20

    def __post_init__(self):
        require(type(self.pages) is int and 0 <= self.pages <= PAGES)
        require(type(self.slots) is int and 0 <= self.slots <= SLOTS)
        require(type(self.fuel) is int and 1 <= self.fuel <= MAX_FUEL)


@dataclass(frozen=True)
class Space:
    present: bool
    initial: int
    maximum: int


@dataclass(frozen=True)
class Segment:
    table: bool
    offset: int
    count: int
    start: int
    end: int


@dataclass(frozen=True)
class Plan:
    digest: str
    limits: Limits
    memory: Space
    table: Space
    functions: int
    segments: tuple
    data: bytes = field(repr=False)

    def initial(self):
        """Replay initial data and element writes in binary order."""
        memory = bytearray(PAGE*self.memory.initial)
        table = [None]*self.table.initial
        for s in self.segments:
            end = s.offset+s.count
            if s.table:
                require(end <= len(table))
                cursor = s.start
                for i in range(s.offset, end):
                    value, cursor = _index(self.data, cursor, s.end)
                    require(value < self.functions)
                    table[i] = value
                require(cursor == s.end)
            else:
                require(end <= len(memory) and s.end-s.start == s.count)
                memory[s.offset:end] = self.data[s.start:s.end]
        return memory, tuple(table)


def _index(data, start, stop):
    value = 0
    for i in range(5):
        pos = start+i
        require(pos < stop)
        b = data[pos]
        value |= (b & 127) << (7*i)
        if b < 128:
            require(value <= 0xffffffff)
            return value, pos+1
    raise Refused()


def _space(present, low, high, grant):
    require(present in (0, 1) and low <= high <= grant and (present or high == 0))
    return Space(bool(present), low, high)


def plan(data, limits=Limits()):
    require(type(data) is bytes and 8 <= len(data) <= MAX_BYTES and type(limits) is Limits)
    wire = bytearray(8*(HEADER+STRIDE*MAX_SEGMENTS))
    size = gate().call("plan", data, limits.pages, limits.slots, wire)
    require(HEADER <= size <= len(wire)//8)
    words = unpack_from(f"<{size}Q", wire)
    memory = _space(*words[:3], limits.pages)
    table = _space(*words[3:6], limits.slots)
    functions, count, sections, revision = words[6:10]
    require(revision == 1 and functions <= 16384 and sections <= 4096 and size == HEADER+STRIDE*count)
    previous, segments = 8, []
    for i in range(HEADER, size, STRIDE):
        kind, offset, length, start, end = words[i:i+STRIDE]
        region = table if kind else memory
        capacity = region.initial*(1 if kind else PAGE)
        require(kind in (0, 1) and region.present and offset+length <= capacity)
        require(previous <= start <= end <= len(data) and length <= end-start)
        require(kind or length == end-start)
        require(not kind or not segments or segments[-1].table)
        segments.append(Segment(bool(kind), offset, length, start, end))
        previous = end
    # Validate the type, code, global and export sections even when the
    # guest never instantiates. There is no Wasmtime linker or host import.
    try:
        with engine() as validator:
            wasm.Module.validate(validator, data)
    except wasm.WasmtimeError:
        raise Refused() from None
    return Plan(blake3(data).hexdigest(), limits, memory, table, functions, tuple(segments), data)
