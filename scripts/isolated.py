"""Host the Vesper program entry ABI in a fresh bounded store for each call."""
import wasmtime as w
from wasmtime.component import Component, Linker


def require(valid):
    if not valid:
        raise ValueError("unexpected Vesper component interface")


class Isolated:
    """Load a Vesper byte-slice component. No host imports or WASI."""

    def __init__(self, path, *, memory=512 << 20):
        self.memory = memory
        config = w.Config()
        config.consume_fuel = True
        config.wasm_component_model = True
        config.memory_reservation = self.memory
        config.max_wasm_stack = 2 << 20
        # Compile the large Vesper query engine once per toolchain.
        # Wasmtime manages cache keys and compatibility checks. Never
        # deserialize caller-supplied native images.
        config.cache = True
        config.cranelift_opt_level = "none"
        self.engine = w.Engine(config)
        self.component = (Component(self.engine, path) if isinstance(path, bytes) else
                          Component.from_file(self.engine, path))
        require(not self.component.type.imports(self.engine))
        self.linker = Linker(self.engine)

    def call(self, source, fuel):
        # A separate Store per query. No WASI, paths, ambient imports or retained
        # guest pointers. A trap cannot spoil the heap of the next revision.
        with w.Store(self.engine) as store:
            store.set_limits(memory_size=self.memory, instances=8, tables=8, memories=4)
            store.set_fuel(fuel)
            instance = self.linker.instantiate(store, self.component)
            entry = instance.get_export_index(store, "vesper:program/entry@0.1.0")
            require(entry is not None)
            index = instance.get_export_index(store, "main", entry)
            require(index is not None)
            main = instance.get_func(store, index)
            require(main is not None)
            packet = main(store, source)
            main.post_return(store)
            return packet
