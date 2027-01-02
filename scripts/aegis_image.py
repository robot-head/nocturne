"""Verify a signed OCI generation and prepare an authority-free Linux process."""
from dataclasses import dataclass
import json
import re
import stat
import struct

from aegis_oci import BOM, FORMAT, GPU_ARCH, META, document, engine, mapping, process, sha, text, vector
from aegis_unpack import MAX_LAYER, MAX_NAMES
from astral_manifest import check, fields
from astral_pager import Pager
from castore import canonical

FILES = b"rootfs/files/"
KINDS = {stat.S_IFREG: 0, stat.S_IFDIR: 1, stat.S_IFLNK: 2}
DEFAULT_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


@dataclass(frozen=True)
class Entry:
    mode: int
    uid: int
    gid: int
    size: int


class Image:
    def __init__(self, store, target, *, memory=512, fuel=4 << 20, tiers=3, gpu=0):
        self.store, self.arch = store, store.arch
        self.pkg = store.package(target)
        manifest, tree = self.pkg.manifest, self.pkg.tree
        check(manifest.kind == "sysroot" and manifest.entry == b"oci.json"
              and not manifest.identity.cbom, "expected a signed OCI sysroot")
        doc = document(tree.read(b"oci.json", limit=META))
        fields(doc, ("format", "root", "arch", "manifest", "process"))
        self.root = tree.index.nodes.get(b"rootfs")
        check(doc["format"] == FORMAT and doc["arch"] == self.arch and self.root
              and self.root.hex() == doc["root"], "wrong OCI root or platform")
        sha(doc["manifest"])
        self.source, self.process = doc["manifest"], process(mapping(doc["process"]))
        check(self.process == doc["process"])
        wire = tree.read(b"oci.cbom", limit=BOM.size)
        check(16 <= memory <= 4096 and 0 < fuel <= 1 << 24)
        # Inspection can read a request but cannot supply a launch grant.
        check(gpu is None or type(gpu) is int and gpu in (0, 1, 2))
        check(engine().call("admit", wire, self.root, memory, fuel, tiers, 3 if gpu is None else gpu, 0),
              "Aegis tier, resource or device request exceeds policy")
        _, self.memory, self.fuel, self.tier, self.gpu, _ = BOM.unpack(wire)
        check((not self.gpu or GPU_ARCH.get(self.gpu) == self.arch)
              and (gpu is None or gpu == self.gpu), "wrong GPU request or platform")
        self.cbom = wire
        self.entries = self._index(tree)

    def _index(self, tree):
        try:
            rows = json.loads(tree.read(b"rootfs/metadata", limit=8 << 20).decode())
        except RecursionError:
            raise ValueError("metadata nesting limit exceeded") from None
        check(type(rows) is list and 1 <= len(rows) <= MAX_NAMES)
        entries, total = {}, 0
        for row in rows:
            check(type(row) is list and len(row) == 4 and type(row[0]) is str)
            key, mode, uid, gid = row
            key = canonical(key)
            check(key not in entries and key > next(reversed(entries), b""))
            parent = key.rpartition(b"/")[0]
            check(not parent or (parent in entries and stat.S_ISDIR(entries[parent].mode)))
            check(all(type(n) is int and 0 <= n < 0xffffffff for n in row[1:]))
            kind = KINDS.get(stat.S_IFMT(mode))
            check(kind is not None and mode == engine().call("mode", kind, mode & 0o777))
            item = tree.index.entries.get(FILES+key)
            check(item and item.directory == stat.S_ISDIR(mode))
            if stat.S_ISLNK(mode):
                check(0 < item.size <= 4095)
            total += item.size
            check(total <= MAX_LAYER)
            entries[key] = Entry(mode, uid, gid, item.size)
        check(len(entries) == sum(key.startswith(FILES) for key in tree.index.entries))
        return entries

    def summary(self):
        return dict(**self.pkg.summary(), source=self.source, rootfs=self.root.hex(), arch=self.arch,
                    files=len(self.entries), region_mib=self.memory, fuel=self.fuel, tier=self.tier,
                    network=False, gpu=False, gpu_request=self.gpu, process=self.process)

    def file(self, key, checkpoint=lambda: None):
        entry = self.entries[key]
        check(not stat.S_ISDIR(entry.mode))
        raw = self.pkg.tree.read(FILES+key, limit=MAX_LAYER, checkpoint=checkpoint)
        if stat.S_ISLNK(entry.mode):
            check(b"\0" not in raw)
        return raw

    def read(self, path, offset, size):
        key = canonical(path)
        entry = self.entries.get(key)
        check(entry and stat.S_ISREG(entry.mode) and 0 <= offset <= entry.size
              and 0 <= size <= 1 << 20, "expected a regular guest file and a bounded range")
        if not size or offset == entry.size:
            return b""
        with Pager(self.store, self.pkg.number, path=FILES+key) as pager:
            return pager.read(offset, min(entry.size-offset, size))

    def _account(self, kind, name, count):
        key = b"etc/"+kind
        entry = self.entries.get(key)
        check(entry and stat.S_ISREG(entry.mode) and entry.size <= 1 << 20,
              "a named guest account needs a regular image account database")
        matches = [line.split(b":") for line in self.file(key).splitlines()
                   if line.partition(b":")[0] == name.encode()]
        check(len(matches) == 1 and len(matches[0]) >= count+2, "ambiguous or missing guest account")
        values = matches[0][2:2+count]
        check(all(re.fullmatch(rb"[0-9]{1,10}", n) for n in values))
        return tuple(map(int, values))

    def identity(self):
        user, _, group = self.process["User"].partition(":")
        if user.isdecimal() or user == "root":
            uid = gid = 0 if user == "root" else int(user)
        else:
            uid, gid = self._account(b"passwd", user, 2)
        if group:
            if group == "root" or group.isdecimal():
                gid = 0 if group == "root" else int(group)
            else:
                gid, = self._account(b"group", group, 1)
        check(0 <= uid < 0xffffffff and 0 <= gid < 0xffffffff)
        return uid or 65534, gid or 65534

    def control(self, args, *, entry=None, cwd=None, wayland=False):
        cfg = self.process
        argv = vector((cfg["Entrypoint"] if entry is None else [text(entry)])
                      + (list(args) if args or entry is not None else cfg["Cmd"]))
        check(argv and argv[0], "missing Linux command")
        env = dict(v.split("=", 1) for v in cfg["Env"])
        env.setdefault("PATH", DEFAULT_PATH)
        env.pop("WAYLAND_SOCKET", None)
        env.pop("NOCTURNE_GPU_FD", None)
        env.pop("NOCTURNE_GPU", None)
        if self.gpu:
            env.update(NOCTURNE_GPU_FD="4", NOCTURNE_GPU="ad102" if self.gpu == 1 else "agx")
        if wayland:
            check(self.identity()[0] != 65533, "reserved Wayland identity")
            env.update(WAYLAND_SOCKET="3", XDG_RUNTIME_DIR="/tmp")
        environ = vector([k+"="+v for k, v in env.items()])
        exe = argv[0]
        if "/" not in exe:
            for directory in env["PATH"].split(":"):
                candidate = directory.rstrip("/") + "/" + exe
                if directory.startswith("/") and candidate[1:].encode() in self.entries:
                    exe = text(candidate)
                    break
            else:
                raise ValueError("guest executable not found in PATH")
        workdir = text(cwd if cwd is not None else cfg["WorkingDir"])
        check(workdir.startswith("/"))
        # Linux RLIMIT_CPU is denominated in integral seconds.
        limits = (*self.identity(), len(argv), len(environ), (self.fuel+1048575)//1048576)
        raw = struct.pack("<5I", *limits) + b"".join(
            word.encode()+b"\0" for word in (workdir, exe, *argv, *environ))
        check(len(raw) <= 65536, "process configuration exceeds 64 KiB")
        return raw
