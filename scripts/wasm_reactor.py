"""Import-free Wasmtime compatibility lane for prebuilt, isolated reactors.

The proof checks the descriptor and image binding. Cranelift and the
Wasmtime execution engine are trusted in this lane. No serialized compiled
module, success flag, linker or WASI context is accepted from a caller.
"""
from contextlib import ExitStack, closing
from dataclasses import dataclass

from blake3 import blake3
import wasmtime as wasm

from wasm_plan import PAGE, MAX_FUEL, Limits, Refused, engine, plan, require
import wasm_proof

MAX_INPUT = 4 << 20
MAX_REPLY = MAX_INPUT+16


@dataclass(frozen=True)
class Reply:
    data: bytes
    remaining: int


def interface(module):
    functions = {"address": (1, 1), "decode": (3, 1), "_initialize": (0, 0)}
    exports = {exp.name: exp.type for exp in module.exports}
    require(not module.imports and isinstance(exports.get("memory"), wasm.MemoryType))
    for name, (count, returns) in functions.items():
        if name == "_initialize" and name not in exports:
            continue
        func = exports.get(name)
        require(isinstance(func, wasm.FuncType))
        require(list(map(str, func.params)) == ["i32"]*count)
        require(list(map(str, func.results)) == ["i32"]*returns)
    return "_initialize" in exports


class Reactor:
    def __init__(self, binary, *, limits=Limits(fuel=MAX_FUEL)):
        self.descriptor = plan(binary, limits)
        require(self.descriptor.memory.present)
        with ExitStack() as resources:
            self._engine = resources.enter_context(engine())
            self._module = resources.enter_context(wasm.Module(self._engine, binary))
            self._initialize = interface(self._module)
            self._image = blake3(self._module.serialize()).digest()
            self.receipt = wasm_proof.replay(self.descriptor, self._image)
            self._check()
            self._resources = resources.pop_all()

    def _check(self):
        require(self.receipt.binding == wasm_proof.binding(self.descriptor, self._image).hex())
        require(self.receipt.evidence.closure.controls == 42)

    def close(self):
        self._resources.close()
        self._resources = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def dispatch(self, kind, data, prefix=0):
        with closing(self.series([(kind, data, prefix)], instructions=self.descriptor.limits.fuel)) as replies:
            return next(replies)

    def series(self, commands, *, instructions):
        """One instance per stream. Each turn and the complete stream are fuel-bounded."""
        require(self._resources and type(instructions) is int and 1 <= instructions <= 1 << 33)
        self._check()
        try:
            with wasm.Store(self._engine) as store:
                limit = self.descriptor.limits
                store.set_limits(memory_size=limit.pages*PAGE, table_elements=limit.slots,
                                 instances=1, tables=1, memories=1)
                store.set_fuel(min(limit.fuel, instructions))
                exports = wasm.Instance(store, self._module, []).exports(store)
                if self._initialize:
                    exports["_initialize"](store)
                memory = exports["memory"]
                instructions -= min(limit.fuel, instructions)-store.get_fuel()
                for turn, (kind, data, prefix) in enumerate(commands):
                    require(turn < 65536 and instructions > 0)
                    require(self._resources and type(data) is bytes and 0 < len(data) <= MAX_INPUT)
                    require(type(prefix) is int and 0 <= prefix <= len(data))
                    require(type(kind) is int and 0 < kind <= 255)
                    quantum = min(limit.fuel, instructions)
                    store.set_fuel(quantum)
                    source = exports["address"](store, 0)
                    target = exports["address"](store, 1)
                    capacity = memory.data_len(store)
                    require(0 <= source <= capacity-len(data) and 0 <= target < capacity)
                    require(memory.write(store, data, source) == len(data))
                    size = exports["decode"](store, kind, len(data), prefix)
                    require(0 < size <= MAX_REPLY and target+size <= memory.data_len(store))
                    require(target+size <= source or source+len(data) <= target)
                    payload = bytes(memory.read(store, target, target+size))
                    require(len(payload) == size)
                    remaining = store.get_fuel()
                    instructions -= quantum-remaining
                    yield Reply(payload, remaining)
        except (wasm.WasmtimeError, wasm.Trap, IndexError):
            raise Refused() from None
