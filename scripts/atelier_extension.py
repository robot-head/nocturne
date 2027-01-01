"""Zero-import, signed refactors on immutable Folio ranges."""
from dataclasses import dataclass, replace
import struct

from astral_manifest import check
from astral_pager import Pager
import astral_wasm
from folio_metrics import BYTES
from sumtree import SumTree
from wasm_integer import decode, I64, Signature
from wasm_native import prepare_all
from wasm_plan import plan


# edit_v1 receives a byte count and eight little-endian words. The package
# declares all-zero input slots so launch parameters cannot inject state.
EXPORT = "edit_v1"
SLOTS = (0,)*9
UNCHANGED = (1 << 64)-1
WINDOW = struct.Struct("<8Q")


@dataclass(frozen=True, slots=True)
class Region:
    tree: SumTree
    start: int
    end: int

    def bounds(self):
        check(type(self.tree) is SumTree and type(self.start) is type(self.end) is int)
        check(0 <= self.start <= self.end <= self.tree.summary.size)
        return (self.tree.position(self.start, BYTES).scalar,
                self.tree.position(self.end, BYTES).scalar)

    def args(self):
        lo, hi = self.bounds()
        check(self.end-self.start <= WINDOW.size, "extension selection exceeds 64 bytes")
        data = b"".join(self.tree.parts(lo, hi))
        return (len(data), *WINDOW.unpack(data.ljust(WINDOW.size, b"\0")))


@dataclass(frozen=True, slots=True)
class Proposal:
    region: Region
    replacement: str | None
    package: str
    binding: str

    def apply(self, tree):
        if tree is not self.region.tree:
            raise ValueError("stale extension result")
        if self.replacement is None:
            return tree
        lo, hi = self.region.bounds()
        return tree.splice(lo, hi-lo, self.replacement)


def unpack(word):
    check(type(word) is int and 0 <= word <= UNCHANGED, "invalid result")
    if word == UNCHANGED:
        return None
    count = word >> 56
    data = word.to_bytes(8, "little")[:7]
    check(count <= len(data) and not any(data[count:]), "noncanonical extension result")
    return data[:count].decode("utf-8")


def propose(store, root, regions, *, checkpoint=lambda: None):
    """Require an exact signed root. Never switch the active profile or give
    the extension a source path, wallet, grant, clipboard or mutable rope.
    """
    check(type(root) is bytes and len(root) == 32)
    check(type(regions) is tuple and 1 <= len(regions) <= 32)
    check(all(type(r) is Region for r in regions))
    inputs = tuple(r.args() for r in regions)
    pkg = store.package(root)
    task = astral_wasm.request(pkg.tree, pkg.manifest, store.arch, checkpoint)
    check(task.export == EXPORT and task.args == SLOTS, "expected edit_v1 with empty slots")
    with Pager(store, root) as pager:
        check(pager.read(0, pager.file.size, checkpoint=checkpoint) == task.binary)
    program = decode(plan(task.binary, task.limits), task.export, SLOTS)
    check(program.functions[program.entry].signature == Signature((I64,)*len(SLOTS), I64),
          "unknown extension ABI")
    checkpoint()
    # Specialize on the explicit input, then freshly prove every image before
    # running any. Proofs over the empty slots would not bind these arguments.
    prepared = prepare_all(tuple(replace(task, args=args) for args in inputs))
    output = []
    for region, ready in zip(regions, prepared, strict=True):
        checkpoint()
        result = ready.execute()
        check(result.status == "ok", "extension trapped")
        output.append(Proposal(region, unpack(result.value), root.hex(), result.receipt.binding))
    checkpoint()
    return tuple(output)
