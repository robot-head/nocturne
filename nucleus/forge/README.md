# Forge boot tables

The supervisor and boot images link the checked-in [dispatcher](../src/dispatch.ves)
and [VirtIO register offsets](../../drivers/transport/src/mmio.ves). The build-time macro
runs outside the Nucleus. It has no WASI imports, host file handles or
access to guest memory.

The component embeds the [syscall table](data/syscalls.tbl) and a
[CMSIS-SVD description](data/virtio.svd) of the 24 registers used on the
QEMU RV64 board. Its only runtime input is a Forge entry name.
`dispatch` emits nested full-word comparisons. A register entry returns
its decimal offset. The SVD reader accepts the compact single-register
rows in that file. It is intentionally specific to this board description.

From the repository root, after setting up the pinned Vesper compiler,
run the following commands when editing the two input tables.

~~~sh
sh scripts/vesper-source.sh
python3 scripts/forge.py --write
sh scripts/test-forge.sh
sh scripts/test-nucleus.sh
sh scripts/test-rv64.sh
sh scripts/test-ports.sh
~~~

`vesper forge wasm expand` launches [the host](../../scripts/forge_host.py)
for each expression. It passes a fresh output directory and a fuel budget.
The host starts a separate 16 MiB store, refuses imports and writes a new
file only for a bounded ASCII reply. Ordinary compilation of a macro
declaration must produce E0145.

The generator independently reads the SVD with an XML parser, checks
32-bit alignment and distinct offsets inside a device page, and matches
the entire syscall table to the public enum. It compares every Forge
result with that interpretation, exposes the checked functions or
constants in Vesper module syntax, formats and type-checks both outputs,
then checks for drift by default. Package lint must still cover every
function. The QEMU replays exercise these same outputs through the trap
path and the split queue on a disposable disk.
