"""Call small scalar and borrowed byte-slice exports from a Vesper package."""
import ctypes as c
import json
import os
from pathlib import Path
import subprocess

from rv64 import VESPER, require

Word = c.c_uint64
Words = Word * 3


def compile_object(package, work, name, exports, triple=None, foreign=(), quiet=False):
    obj = work / (name + ".o")
    path = work / (name + ".json")
    target = ["--target", triple] if triple else []
    subprocess.run([VESPER, "build", package, "--lib", "--lib-name", name,
                    "--interface", path, *target, "--simple", "-o", obj], check=True,
                   stdout=subprocess.DEVNULL if quiet else None)
    abi = json.loads(path.read_bytes())
    expected = dict(exports)
    require(abi["abi"] == "vesper.native.export-abi/2" and abi["library"] == name,
            "unsupported library ABI")
    for f in abi["functions"]:
        args = expected.pop(f["name"], None)
        require(args is not None and f["symbol"] == f"vesper_{name}_{f['name']}" and
                len(f["params"]) == len(args) and not f["result_pointer"] and
                f["result"] == {"kind": "scalar", "name": "u64"} and
                f["result_words"] == 1 and not f["errors"] and
                sorted(f.get("foreign", [])) == sorted(foreign), "unexpected export")
        for p, want in zip(f["params"], args):
            is_slice = want in ("bytes", "buffer")
            ty = ({"kind": "slice", "elem": {"kind": "scalar", "name": "u8"}}
                  if is_slice else {"kind": "scalar", "name": want})
            require(p["pointer"] == is_slice and p["ty"] == ty and
                    p["pass"] == ("inout" if want == "buffer" else "in"), "wrong parameter ABI")
    require(not expected, "missing library export")
    return obj


class Library:
    """The same view layout as vesper-port-abi::with_slice, valid for one call."""

    def __init__(self, package, work, name, exports, *, quiet=False):
        obj = compile_object(package, Path(work), name, exports, quiet=quiet)
        lib = obj.with_suffix(".so")
        subprocess.run([os.environ.get("CC", "cc"), "-shared", obj, "-Wl,-z,defs",
                        "-o", lib], check=True)
        self._bind(lib, name, exports)

    @classmethod
    def open(cls, lib, name, exports):
        instance = cls.__new__(cls)
        instance._bind(lib, name, exports)
        return instance

    def _bind(self, lib, name, exports):
        self.lib = c.CDLL(str(lib.resolve()))
        self.exports = exports
        self.functions = {}
        for key, args in exports.items():
            f = getattr(self.lib, f"vesper_{name}_{key}")
            f.argtypes = [c.POINTER(Word) if kind in ("bytes", "buffer") else Word
                          for kind in args]
            f.restype = Word
            self.functions[key] = f

    def call(self, key, *params):
        args = []
        keep = []
        kinds = self.exports[key]
        require(len(params) == len(kinds), "wrong Vesper argument count")
        for value, kind in zip(params, kinds):
            if kind in ("bytes", "buffer"):
                if kind == "buffer":
                    require(isinstance(value, bytearray), "mutable export requires a bytearray")
                    data = (c.c_ubyte * len(value)).from_buffer(value)
                else:
                    data = c.create_string_buffer(value)
                n = len(value)
                header = Words(n, n, c.addressof(data))
                args.append(Words(c.addressof(header), 0, n))
                keep.extend((header, data))
            else:
                require(kind in ("u8", "u16", "u32", "u64") and
                        0 <= value < (1 << int(kind[1:])), "scalar out of range")
                args.append(value)
        return self.functions[key](*args)
