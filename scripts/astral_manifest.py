"""Parse the intentionally declarative Loom subset used for system deployment."""
from dataclasses import dataclass
import re
import tomllib
from types import MappingProxyType

from astral_profile import Realisation, satisfies
from calculus import MAX_VERSION, MAX_KEY, MAX_EDGES, Package, Requirement, native, resolve, words
from castore import canonical
from castore_hash import digest

# Stable bit assignments within the VPKG v1 profile. Never sort or infer
# these numbers from the packages an untrusted publisher sends.
CAPABILITIES = (
    "Alloc", "Fail", "Isa", "Pulse", "Region", "ConstTime", "Realtime", "DetFloat",
    "Mmio", "Dma", "Ffi[Board]", "Ffi[Virt]", "Ffi[VendorPhy]", "FsRead", "FsWrite",
    "IoReap", "NetBroker", "Trace", "TraceRead", "SysStat", "ChorusPod", "StoreAdmin",
    "GraftAdmin", "CapAdmin", "KeyBroker", "Gpu", "Display", "Input", "Clipboard",
    "FaultPolicy", "SchedPolicy", "CacheEvict", "Polymorph", "Xdp", "Cxl", "Clock",
    "Irq", "VSpace", "Entropy", "Workspace", "Conduit", "Origin", "Wasm", "Window",
    "Ffi[InitialTask]", "Ffi[Worker]", "SystemBoot",
)
BITS = {name: 1 << i for i, name in enumerate(CAPABILITIES)}
ALL_CAPS = (1 << len(CAPABILITIES))-1
SLOTS = frozenset(("SchedPolicy", "CacheEvict", "FaultPolicy", "Polymorph"))
KINDS = frozenset(("data", "system", "sysroot", "wasm", "application", "driver", "kernel", "graft", "xdp"))
NATIVE = KINDS-{"data", "system", "sysroot", "wasm"}
ISA = frozenset(("rv64", "aarch64", "x86_64"))
METADATA_LIMIT = 1 << 20
VERSION = r"(0|[1-9][0-9]{0,6})"
NAME = re.compile(r"@[a-z][a-z0-9-]{0,30}/[a-z][a-z0-9-]{0,62}")
PROTECTED = (b".elf", b".a", b".so", b".vsys", b".o", b".wasm")


def check(test, message="invalid package metadata"):
    if not test:
        raise ValueError(message)


def fields(obj, required, optional=()):
    check(type(obj) is dict and set(required) <= obj.keys() <= set(required) | set(optional),
          "missing or unsupported manifest field")


def name(text):
    check(type(text) is str and NAME.fullmatch(text), "invalid package name")
    return text


def strings(values):
    check(type(values) is list and all(type(x) is str for x in values))
    check(len(set(values)) == len(values), "duplicate manifest value")
    return values


def mask(values):
    keys = strings(values)
    check(all(s in BITS for s in keys), "unknown capability")
    return sum(BITS[k] for k in keys)


def caps(bits):
    check(type(bits) is int and 0 <= bits <= ALL_CAPS, "unknown capability bit")
    return tuple(k for k in CAPABILITIES if BITS[k] & bits)


def version(text, *, partial=False):
    check(type(text) is str)
    parts = text.split(".")
    check(len(parts) == 3 or partial and len(parts) == 2)
    check(all(re.fullmatch(VERSION, part) for part in parts))
    values = [int(part) for part in parts]
    check(max(values) < 1 << 21, "version component overflow")
    major, minor, patch = (values+[0])[:3]
    return (major << 42) | (minor << 21) | patch


def interval(text):
    check(type(text) is str and text)
    if text[0] not in "^~":
        low = version(text.removeprefix("="))
        return low, low+1
    low = version(text[1:], partial=True)
    if text[0] == "^" and low >> 42:
        shift = 42
    elif text[0] == "~" or low >> 21 or text.count(".") == 1:
        shift = 21
    else:
        shift = 0
    return low, min(MAX_VERSION, ((low >> shift)+1) << shift)


def root_bytes(text):
    check(type(text) is str and re.fullmatch("[0-9a-f]{64}", text), "expected a full BLAKE3 root")
    return bytes.fromhex(text)


def read_document(tree, path):
    try:
        data = tree.read(path, limit=METADATA_LIMIT)
        return tomllib.loads(data.decode("utf-8"))
    except (FileNotFoundError, IsADirectoryError, UnicodeError, tomllib.TOMLDecodeError,
            RecursionError) as exc:
        raise ValueError("missing or invalid Loom metadata") from exc


@dataclass(frozen=True)
class Stub:
    name: str
    interface: str
    mask: int = 0

    def invoke(self, *_):
        raise PermissionError("dependency disabled in this realisation")


@dataclass(frozen=True)
class Edge:
    name: str
    root: bytes
    pinned: int
    low: int
    high: int
    grant: int


def dependencies(table, pinned, features, ceiling):
    check(type(table) is dict)
    check(type(pinned) is dict and len(table) <= MAX_KEY)
    enabled = set(strings(features))
    edges, stubs = [], []
    for label, request in sorted(table.items()):
        name(label)
        fields(request, ("version", "grant"), ("optional", "interface"))
        low, high = interval(request["version"])
        permissions = mask(request["grant"])
        optional = request.get("optional", False)
        check(type(optional) is bool)
        if optional:
            interface = request.get("interface")
            check(type(interface) is str and re.fullmatch("[A-Z][a-zA-Z0-9_]{0,63}", interface))
            if label not in enabled:
                stubs.append(Stub(label, interface))
                continue
            enabled.remove(label)
        else:
            check("interface" not in request)
        check(satisfies(ceiling, permissions), "dependency grant exceeds parent")
        lock = pinned.get(label)
        fields(lock, ("version", "root"))
        exact = version(lock["version"])
        check(low <= exact < high, "pinned version is out of range")
        edges.append(Edge(label, root_bytes(lock["root"]), exact, low, high, permissions))
    check(not enabled and set(pinned) == {e.name for e in edges}, "unused or missing lock")
    return tuple(edges), tuple(stubs)


@dataclass(frozen=True)
class Manifest:
    name: str
    version: int
    version_text: str
    identity: Realisation
    kind: str
    entry: bytes | None
    arch: str | None
    slot: str | None
    startup: tuple
    edges: tuple
    stubs: tuple
    files: object
    model: str | None
    text: bytes | None

    @property
    def root(self):
        return self.identity.root

    def verify_files(self, tree, checkpoint=lambda: None):
        for path, expected in self.files.items():
            checkpoint()
            check(digest(tree.read(path, checkpoint=checkpoint)) == expected, "locked file changed")


def load(tree, *, policy=ALL_CAPS, stamp=0):
    doc = read_document(tree, b"Loom.toml")
    lock = read_document(tree, b"Loom.lock")
    fields(doc, ("package", "astral"), ("dependencies",))
    fields(lock, ("format",), ("dependencies", "files", "proof", "firmware"))
    check(type(lock["format"]) is int and lock["format"] == 1)
    package, config = doc["package"], doc["astral"]
    fields(package, ("name", "version", "edition", "capability_ceiling"))
    fields(config, ("kind",), ("entry", "arch", "slot", "startup", "features"))
    check(package["edition"] == "2026")
    bits = mask(package["capability_ceiling"])
    check(satisfies(policy, bits), "publisher or system ceiling exceeded")
    kind = config["kind"]
    check(type(kind) is str and kind in KINDS)
    arch, slot, entry = config.get("arch"), config.get("slot"), None
    if kind in ("application", "driver", "kernel") or kind == "graft" and arch is not None:
        check(type(arch) is str and arch in ISA)
    else:
        check(arch is None)
    if kind == "graft":
        check(type(slot) is str and slot in SLOTS and bits & BITS[slot])
    else:
        check(slot is None)
    if kind == "xdp":
        check(bits & BITS["Xdp"])
    if kind in ("data", "system"):
        check("entry" not in config)
    else:
        check(type(config.get("entry")) is str)
        entry = canonical(config["entry"])
        check(entry in tree.index.entries and not tree.index.entries[entry].directory)
        check(entry not in (b"Loom.toml", b"Loom.lock"))
        check(tree.index.entries[entry].size > 0)
    startup = config.get("startup", [])
    check(type(startup) is list and len(startup) <= 256)
    check(all(type(i) is int and entry and 0 <= i < len(tree.index.entries[entry].leaves)
              for i in startup))
    check(len(set(startup)) == len(startup))
    files = lock.get("files", {})
    check(type(files) is dict)
    pinned = {canonical(path): root_bytes(key) for path, key in files.items()}
    needed = {path for path, row in tree.index.entries.items()
              if not row.directory and (path.endswith(PROTECTED) or row.mode & 4)}
    if entry:
        needed.add(entry)
    if "firmware" in lock:
        from astral_firmware import layout
        check(not needed, "host executable in firmware package")
        needed = layout(tree, doc, lock)
    check(needed == pinned.keys(), "executable or foreign file is not locked")
    if kind == "sysroot":
        # These are read-only development inputs. They cannot be activated as
        # applications, opened with execute permission or inherit other grants.
        check(not bits and not doc.get("dependencies") and not config.get("features"))
        check(all(e.mode == (13 if e.directory else 1) for e in tree.index.entries.values()),
              "sysroot contains writable or executable files")
    elif "firmware" not in lock:
        check(kind in NATIVE or needed == ({entry} if entry else set()), "unprivileged native payload")
    model = text = None
    if kind in NATIVE:
        proof = lock.get("proof")
        fields(proof, ("model", "text"))
        model = proof["model"]
        check(type(model) is str and re.fullmatch("[a-z][a-z0-9_-]{0,62}", model))
        text = root_bytes(proof["text"])
    else:
        check("proof" not in lock)
    edges, stubs = dependencies(doc.get("dependencies", {}), lock.get("dependencies", {}),
                                config.get("features", []), bits)
    return Manifest(name(package["name"]), version(package["version"]), package["version"],
                    Realisation(tree.index.root, bits, stamp), kind, entry, arch, slot,
                    tuple(startup), edges, stubs, MappingProxyType(pinned), model, text)


def _locked_graph(root, lookup):
    """Load only exact requested roots. Refuse shadowing and cycles."""
    pending = [(root, False)]
    active, known, names = set(), {}, {}
    order = []
    total_edges = 0
    while pending:
        key, finish = pending.pop()
        if finish:
            active.remove(key)
            order.append(known[key])
            continue
        check(key not in active, "dependency cycle")
        if key in known:
            continue
        check(len(known) < MAX_KEY, "package closure too large")
        row = lookup(key)
        check(row.root == key, "wrong dependency root")
        check(row.name not in names, "multiple packages bind the same name")
        names[row.name] = key
        known[key] = row
        total_edges += len(row.edges)
        check(total_edges <= MAX_EDGES, "package graph too large")
        active.add(key)
        pending.append((key, True))
        pending.extend((e.root, False) for e in reversed(row.edges))
    slots = {k: i for i, k in enumerate(sorted(known))}
    graph = []
    for item in order:
        edges = []
        for e in item.edges:
            child = known[e.root]
            check(child.name == e.name and child.version == e.pinned, "lock identity mismatch")
            edges.append(Requirement(slots[e.root], e.low, e.high, e.grant))
        graph.append(Package(slots[item.root], item.version, item.identity.cbom, tuple(edges)))
    return order, graph, slots[root]


def inventory(root, lookup, policy):
    """Only aggregate counts for an inspector. No selection or admission result."""
    order, graph, target = _locked_graph(root, lookup)
    check(native(policy, words(graph)) == target+1)
    bits = 0
    for item in order:
        bits |= item.identity.cbom
    return len(order), bits


def closure(root, lookup, policy):
    order, graph, target = _locked_graph(root, lookup)
    check(resolve(policy, graph) == target)
    return tuple(order)
