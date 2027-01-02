"""A bounded guest workspace backed by one non-root Oxbow semisolate."""
from functools import lru_cache
import secrets
import stat
import struct

from astral_manifest import check
import local_library
from oxbow import DIR, EXEC, WRITE, MAX_FILE
from semisolate import Layer
from wallet import DIRECTORY, RO, RW, Wallet, relative


@lru_cache(maxsize=1)
def engine():
    return local_library.load("atelier/linux", "devbox", {
        "admit": ("bytes", "bytes", "u64"),
        "publish": ("u64",)*7,
        "diagnostic": ("u64", "u64", "u64", "word_buffer"),
    }, ("prism", "services/wallet", "services/vesh/lease"))


def unpack(raw):
    """Decode canonical relative names and data only. Never accept guest modes."""
    check(type(raw) is bytes)
    files, pos = {}, 0
    while pos < len(raw):
        check(len(files) < 31 and pos+8 <= len(raw))
        n, = struct.unpack_from("<I", raw, pos)
        pos += 4
        check(n and pos+n+4 <= len(raw))
        key = raw[pos:pos+n]
        check(relative(key) == key and key not in files)
        pos += n
        size, = struct.unpack_from("<I", raw, pos)
        pos += 4
        if size == 0xffffffff:
            files[key] = None
        else:
            check(size <= MAX_FILE and pos+size <= len(raw))
            files[key] = raw[pos:pos+size]
            pos += size
    for path in files:
        parent = path.rpartition(b"/")[0]
        check(not parent or (parent in files and files[parent] is None))
    return files


def collect(wallet, prefix=b""):
    for item in wallet.glob():
        key = prefix+item.name
        if item.mode & DIR:
            yield key, item.mode, None
            yield from collect(wallet.subdir(item.name), key+b"/")
        else:
            yield key, item.mode, item.read()


class Project:
    def __init__(self, parent, wallet):
        self.volume = parent
        self.layer = Layer(parent)
        try:
            self.directory = self.layer.delegate(wallet)
            self.epoch = self.layer.generation
            self.job = secrets.randbits(64) or 1
            self.initial = {key: (mode, data) for key, mode, data in collect(self.directory)}
        except BaseException:
            self.layer.close()
            raise

    @classmethod
    def open(cls, parent, path, *, commit=False, delete=False):
        check(not delete or commit)
        rights = DIRECTORY if delete else RW if commit else RO
        return cls(parent, Wallet.attach(parent, path, rights))

    def pack(self, fs, uid, gid):
        fs.add(b"project", stat.S_IFDIR | 0o700, uid=uid, gid=gid)
        for key, (mode, data) in sorted(self.initial.items()):
            perm = 0o400 | (0o200 if mode & WRITE else 0) | (0o100 if mode & EXEC else 0)
            tag = stat.S_IFDIR if data is None else stat.S_IFREG
            fs.add(b"project/"+key, tag | perm, data or b"", uid=uid, gid=gid)

    def _stage(self, files):
        before = self.initial
        removed = before.keys()-files.keys()
        for path in sorted(removed, reverse=True):
            self.directory.remove(path)
        for path in sorted(files):
            data = files[path]
            if path in before:
                old = before[path][1]
                check((old is None) == (data is None), "unexpected workspace type change")
                if old == data:
                    continue
            if data is None:
                self.directory.mkdir(path)
            else:
                self.directory.write(path, data)

    def finish(self, result, *, commit=False):
        if result.status != 0 or not commit:
            return self.epoch
        self._stage(unpack(result.project))
        proposed = self.layer.generation
        if proposed == self.epoch:
            return self.epoch
        decision = engine().call("publish", self.volume.volume, self.job, self.epoch, proposed,
                                 self.volume.generation, result.status, int(commit))
        check(decision == proposed, "workspace lease expired")
        # commit() checks the parent root again while holding the volume lock.
        return self.layer.commit()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.layer.close()
