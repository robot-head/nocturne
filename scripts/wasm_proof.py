"""Construct an inhabited, per-image theorem from a checked module descriptor."""
from dataclasses import dataclass
from struct import pack

from blake3 import blake3
from proof_closure import Certificate, certify
from rv64 import ROOT
from wasm_plan import PAGE, Plan, plan, require

THEOREMS = tuple("Sandbox."+name for name in (
    "memoryFailure", "tableFailure", "allocated", "noHostImports", "memoryLimit",
    "tableLimit", "initialized", "checkedAccess", "cannotWrap", "lastWriter",
    "disjoint", "fuelDecreases", "exhausted", "inhabited", "insufficient",
    "emptyTable", "moduleAccepted",
))


@dataclass(frozen=True)
class Receipt:
    binding: str
    evidence: Certificate


def binding(module, image):
    """Bind the binary, its plan, the resource contract and the emitted image."""
    require(type(module) is Plan and type(image) is bytes and len(image) == 32)
    digest = blake3(module.data)
    require(digest.hexdigest() == module.digest)
    token = blake3(b"Nocturne/Sandbox/v1\0"+digest.digest()+image)
    limits = module.limits
    token.update(pack("<5Q", limits.fuel, limits.pages, limits.slots, module.functions,
                      len(module.segments)))
    for space in (module.memory, module.table):
        token.update(pack("<3Q", space.present, space.initial, space.maximum))
    for s in module.segments:
        token.update(pack("<5Q", s.table, s.offset, s.count, s.start, s.end))
    return token.digest()


def _natural(n):
    require(type(n) is int and 0 <= n < 1 << 256)
    return str(n)


def _bool(flag):
    require(type(flag) is bool)
    return "true" if flag else "false"


def _row(tag, *values):
    return "⟨"+", ".join((_bool(tag), *map(_natural, values)))+"⟩"


def model(module, token):
    # No free text from the guest enters Lean. Even names and hashes become
    # canonical natural number literals. Memory is measured in bytes here.
    mem, tab, limits = module.memory, module.table, module.limits
    memory = _row(mem.present, mem.initial*PAGE, mem.maximum*PAGE, limits.pages*PAGE)
    table = _row(tab.present, tab.initial, tab.maximum, limits.slots)
    segments = ",\n    ".join(_row(s.table, s.offset, s.count, s.start, s.end)
                              for s in module.segments)
    code = _natural(int.from_bytes(token, "little"))
    descriptor = f"""
namespace Sandbox
set_option maxRecDepth 20000
set_option maxHeartbeats 4000000

def candidate : Plan :=
  ⟨{_natural(len(module.data))}, {memory}, {table}, [],
   [{segments}], {_natural(limits.fuel)}, {code}⟩

theorem moduleAccepted :
    instantiate candidate (some {_natural(mem.initial*PAGE)}) (some {_natural(tab.initial)}) =
    some {code} := by decide

end Sandbox
"""
    return (ROOT/"proofs/Sandbox.lean").read_bytes()+descriptor.encode()


def replay(module, image):
    require(type(module) is Plan and module == plan(module.data, module.limits))
    token = binding(module, image)
    evidence = certify("Sandbox", THEOREMS, source_text=model(module, token))
    require(evidence.closure.roots == THEOREMS)
    return Receipt(token.hex(), evidence)
