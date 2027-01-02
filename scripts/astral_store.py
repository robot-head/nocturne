"""One Oxbow generation ledger and a shared immutable Castore extent pool."""
from contextlib import ExitStack
from dataclasses import dataclass
import os
from pathlib import Path
import stat
import struct
from threading import RLock

import astral_pcc
from astral_manifest import ISA, SLOTS, Manifest, caps, check, closure, inventory, load, root_bytes
from astral_profile import Profile
from astral_shards import POINTER, Shards
from castore import Tree
from key_service import BUNDLE
from oxbow import READ, Volume, format_volume
from semisolate import Layer
from vpkg import Envelope, Publisher, Trust, Vpkg

POLICY = struct.Struct("<8sQII")
BINDING = struct.Struct(f"<Q{BUNDLE}s")
ROW = struct.Struct(f"<32s{POINTER.size}s")
ARCHES = tuple(sorted(ISA))
HEADS = ("system", *sorted(SLOTS))
PER_FILE = 256
MAX_PACKAGES = 4096


def initialize(path, publishers, *, policy=0, arch="rv64"):
    """Create an exclusive store. Only the owning operator sets trust."""
    check(arch in ARCHES and 0 < len(publishers) <= 8)
    caps(policy)
    Trust(publishers)
    body = bytearray(POLICY.pack(b"ASTRAL01", policy, ARCHES.index(arch), len(publishers)))
    for publisher in publishers:
        caps(publisher.ceiling)
        body.extend(BINDING.pack(publisher.ceiling, publisher.bundle))
    path = Path(path)
    path.mkdir(mode=0o700)
    (path/"extents").mkdir(mode=0o700)
    ledger = path/"ledger.ox"
    format_volume(ledger, blocks=512)
    with Volume(ledger, background=False) as fs, Layer(fs) as draft:
        draft.write("policy", body, READ)
        draft.write("profiles", Profile().encode()*len(HEADS))
        draft.commit()
        fs.checkpoint()
    for p in (path, path.parent):
        fd = os.open(p, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def read_policy(data):
    check(len(data) >= POLICY.size)
    magic, ceiling, isa, count = POLICY.unpack_from(data)
    check(magic == b"ASTRAL01" and isa < len(ARCHES) and 0 < count <= 8)
    check(len(data) == POLICY.size+count*BINDING.size)
    caps(ceiling)
    publishers = []
    for mask, bundle in BINDING.iter_unpack(data[POLICY.size:]):
        caps(mask)
        publishers.append(Publisher(bundle, mask))
    return ceiling, ARCHES[isa], Trust(publishers)


@dataclass(frozen=True)
class Installed:
    number: int
    header: Envelope
    tree: Tree
    manifest: Manifest

    def summary(self):
        package = self.manifest
        return dict(generation=self.number, root=package.root.hex(), name=package.name,
                    version=package.version_text, kind=package.kind, publisher=self.header.key.hex(),
                    capabilities=caps(package.identity.cbom),
                    dependencies=[edge.root.hex() for edge in package.edges],
                    stubs=[dict(name=s.name, interface=s.interface, capabilities=[]) for s in package.stubs])


def part(i):
    return f"catalogue-{i:02}"


class Store:
    def __init__(self, path, *, observe=None):
        self._resources = ExitStack()
        self._lock = RLock()
        try:
            fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            self._resources.callback(os.close, fd)
            info = os.fstat(fd)
            check(info.st_uid == os.geteuid() and not info.st_mode & 0o077)
            base = Path(f"/proc/self/fd/{fd}")
            self.fs = self._resources.enter_context(Volume(base/"ledger.ox", background=False, observe=observe))
            self.policy, self.arch, self.trust = read_policy(self.fs.read("policy"))
            self.shards = Shards(base/"extents", self.fs._core)
            self.by_root, self.rows = {}, []
            self._admissions = {}
            self._read_catalogue()
            raw = self.fs.read("profiles")
            check(len(raw) == 24*len(HEADS))
            self.profiles = {name: Profile.decode(raw[24*i:24*(i+1)]) for i, name in enumerate(HEADS)}
            check(all(max(p.current, p.previous) <= len(self.rows) for p in self.profiles.values()))
        except BaseException:
            self.close()
            raise

    def _read_catalogue(self):
        files = {e.name.decode("ascii") for e in self.fs.list()}-{"policy", "profiles"}
        check(len(files)*PER_FILE <= MAX_PACKAGES)
        for i in range(len(files)):
            check(part(i) in files)
            data = self.fs.read(part(i))
            check(0 < len(data) <= PER_FILE*ROW.size and len(data) % ROW.size == 0)
            check(i == len(files)-1 or len(data) == PER_FILE*ROW.size)
            for root, pointer in ROW.iter_unpack(data):
                check(root not in self.by_root)
                self.rows.append((root, pointer))
                self.by_root[root] = len(self.rows)

    def __enter__(self):
        return self

    def close(self):
        self._resources.close()

    def __exit__(self, *_):
        self.close()

    def _number(self, target):
        if isinstance(target, str):
            if target.isascii() and target.isdigit() and len(target) <= 4:
                target = int(target)
            elif target == "current":
                target = self.profiles["system"].current
            else:
                target = root_bytes(target)
        if isinstance(target, bytes):
            target = self.by_root.get(target, 0)
        if type(target) is not int or not 1 <= target <= len(self.rows):
            raise FileNotFoundError("unknown generation")
        return target

    def _admit(self, header, tree):
        return load(tree, policy=self.policy & header.publisher.ceiling, stamp=header.stamp)

    def package(self, target):
        with self._lock:
            self.fs._open()
            number = self._number(target)
            root, pointer = self.rows[number-1]
            data = self.shards.blob(pointer)
            header = Envelope(data, self.trust, root)
            check(len(header.raw) == len(data))
            tree = header.bind(self.shards.read)
            return Installed(number, header, tree, self._admit(header, tree))

    def stage(self, src, *, checkpoint=lambda: None):
        """Stage compressed pages, then atomically publish the package pointer."""
        with self._lock:
            self.fs._open()
            package = Vpkg(src, self.trust)
            header = package.header
            item = self._admit(header, package.tree)
            if header.root in self.by_root:
                prior = self.package(header.root)
                check(item.identity.reusable(prior.manifest.identity))
                return prior, False
            check(len(self.rows) < MAX_PACKAGES)
            writer = self.shards.batch()
            # Emit in file order so a contiguous startup prefix needs
            # one collective read. A duplicate is shared across packages.
            seen = set()
            for entry in package.tree.index.entries.values():
                for key in entry.leaves:
                    if key not in seen:
                        checkpoint()
                        seen.add(key)
                        check(writer.put(package.tree.record(key)) == header.records[key])
            pointer = writer.blob(header.raw)
            writer.flush()
            check(self.shards.blob(pointer) == header.raw)
            name = part(len(self.rows)//PER_FILE)
            prior = self.fs.read(name) if len(self.rows) % PER_FILE else b""
            checkpoint()
            self.fs.write(name, prior+ROW.pack(header.root, pointer))
            self.rows.append((header.root, pointer))
            self.by_root[header.root] = len(self.rows)
            return self.package(header.root), True

    def selection(self, target):
        with self._lock:
            selected = {}

            def lookup(root):
                pkg = self.package(root)
                selected[root] = pkg
                return pkg.manifest

            root = self.rows[self._number(target)-1][0]
            ordered = closure(root, lookup, self.policy)
            return tuple(selected[item.root] for item in ordered)

    def activate(self, target=None, *, slot="system", expected=None, preview=False,
                 checkpoint=lambda: None, uefi=None):
        with self._lock:
            check(slot in HEADS)
            before = self.profiles[slot]
            number = self._number(before.previous if target is None else target)
            after = before.switch(number, expected=expected)
            if uefi is not None:
                check(slot == "system" and not preview, "UEFI trials require a system switch")
                uefi.check(self, before, number)
            packages = self.selection(number)
            top = packages[-1].manifest
            if slot != "system":
                check(top.kind == "graft" and top.slot == slot, "wrong graft or slot")
            else:
                check(top.kind != "graft", "activate a graft only through its designated slot")
            evidence = astral_pcc.admit(packages, self.policy, self.arch, checkpoint)
            result = dict(slot=slot, preview=preview, current=after.current, previous=after.previous,
                          epoch=after.epoch, root=top.root.hex(), closure=[p.number for p in packages])
            if evidence:
                result["proof"] = evidence.summary()
            if uefi is not None:
                result["uefi"] = uefi.confirm(self, before, number, evidence, checkpoint)
            check(self.profiles[slot] == before, "profile changed during audit")
            if not preview and before != after:
                profiles = dict(self.profiles)
                profiles[slot] = after
                raw = b"".join(profiles[name].encode() for name in HEADS)
                checkpoint()
                self.fs.write("profiles", raw)
                self.profiles = profiles
            if not preview:
                self._admissions[slot] = (after, evidence)
            return result

    def policy_for(self, slot):
        """A durable selection still needs fresh replay in a new session."""
        with self._lock:
            self.fs._open()
            check(slot in SLOTS)
            profile = self.profiles[slot]
            if not profile.current:
                return None
            seen, evidence = self._admissions.get(slot, (None, None))
            if seen != profile or not evidence:
                raise PermissionError("selected policy has no live attestation")
            root = self.rows[profile.current-1][0]
            item = evidence.policies[root]
            check(item.slot == slot and item.arch == self.arch)
            return item

    def status(self):
        with self._lock:
            return dict(arch=self.arch, ceiling=caps(self.policy), packages=len(self.rows),
                        records=len(self.shards.locations),
                        profiles={k: dict(current=p.current, previous=p.previous, epoch=p.epoch)
                                  for k, p in self.profiles.items()})

    def timeline(self, slot, known=None):
        """Consistent, read-only A/B metadata. Never start or wait for a proof replay."""
        check(slot in HEADS)
        if not self._lock.acquire(blocking=False):
            raise BlockingIOError()
        try:
            self.fs._open()
            profile = self.profiles[slot]
            seen, live = self._admissions.get(slot, (None, None))
            evidence = live if seen == profile else None
            roots = len(evidence.external.roots) if evidence and evidence.external else 0
            stamp = (slot, profile, self.fs.generation, bool(evidence), roots)
            if stamp == known:
                return None

            def describe(number):
                if not number:
                    return None
                top = self.package(number)

                def lookup(root):
                    return top.manifest if root == top.header.root else self.package(root).manifest

                count, bits = inventory(top.header.root, lookup, self.policy)
                return dict(name=top.manifest.name, version=top.manifest.version_text, number=number,
                            root=top.header.root, publisher=top.header.key, packages=count,
                            cbom=bits)

            return dict(stamp=stamp, slot=slot, epoch=profile.epoch, arch=self.arch,
                        policy=self.policy, current=describe(profile.current),
                        previous=describe(profile.previous), live=bool(evidence), roots=roots)
        finally:
            self._lock.release()
