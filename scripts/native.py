"""Call small scalar and borrowed slice exports from a Vesper package."""
from contextlib import ExitStack
import ctypes as c
import json
import mmap
import os
from pathlib import Path
import subprocess
import sys

from rv64 import VESPER, require

Word = c.c_uint64
Words = Word * 3
# Element type, size in bytes and exclusive access. Lengths in the
# Vesper slice header count elements. Borrow conflicts compare bytes.
SLICES = {"bytes": ("u8", 1, False), "buffer": ("u8", 1, True),
          "words": ("u64", 8, False), "word_buffer": ("u64", 8, True)}


def compile_object(package, work, name, exports, triple=None, foreign=(), quiet=False):
    obj = work / (name + ".o")
    path = work / (name + ".json")
    target = ["--target", triple] if triple else []
    result = subprocess.run([VESPER, "build", package, "--lib", "--lib-name", name,
                             "--interface", path, *target, "--simple", "-o", obj],
                            stdout=subprocess.DEVNULL if quiet else None,
                            stderr=subprocess.PIPE if quiet else None)
    if result.returncode and result.stderr:
        sys.stderr.buffer.write(result.stderr)
    result.check_returncode()
    abi = json.loads(path.read_bytes())
    expected = dict(exports)
    scalar_abi = abi["abi"] == "vesper.native.export-abi/1"
    require((abi["abi"] == "vesper.native.export-abi/2" or
             scalar_abi and not foreign and all(arg not in SLICES
                                                for args in exports.values() for arg in args))
            and abi["library"] == name,
            "unsupported library ABI")
    for f in abi["functions"]:
        args = expected.pop(f["name"], None)
        require(args is not None and f["symbol"] == f"vesper_{name}_{f['name']}" and
                len(f["params"]) == len(args) and not f["result_pointer"] and
                f["result"] == {"kind": "scalar", "name": "u64"} and
                f["result_words"] == 1 and not f["errors"] and
                sorted(f.get("foreign", [])) == sorted(foreign), "unexpected export")
        for p, want in zip(f["params"], args):
            is_slice = want in SLICES
            ty = ({"kind": "slice", "elem": {"kind": "scalar", "name": SLICES[want][0]}}
                  if is_slice else {"kind": "scalar", "name": want})
            require(p["pointer"] == is_slice and p["ty"] == ty and
                    p.get("pass", "in" if scalar_abi else None) == ("inout" if is_slice and SLICES[want][2] else "in"), "wrong parameter ABI")
    require(not expected, "missing library export")
    return obj


class _Buffer(c.Structure):
    """CPython stable ABI Py_buffer (3.11+), acquired with PyBUF_SIMPLE."""

    _fields_ = [("buf", c.c_void_p), ("obj", c.c_void_p),
                ("len", c.c_ssize_t), ("itemsize", c.c_ssize_t),
                ("readonly", c.c_int), ("ndim", c.c_int), ("format", c.c_char_p),
                ("shape", c.POINTER(c.c_ssize_t)), ("strides", c.POINTER(c.c_ssize_t)),
                ("suboffsets", c.POINTER(c.c_ssize_t)), ("internal", c.c_void_p)]


_acquire = c.pythonapi.PyObject_GetBuffer
_acquire.argtypes = [c.py_object, c.POINTER(_Buffer), c.c_int]
_acquire.restype = c.c_int
_release = c.pythonapi.PyBuffer_Release
_release.argtypes = [c.POINTER(_Buffer)]
_release.restype = None


class Library:
    """The same view layout as vesper-port-abi::with_slice, valid for one call."""

    def __init__(self, package, work, name, exports, *, quiet=False):
        obj = compile_object(package, Path(work), name, exports, quiet=quiet)
        lib = obj.with_suffix(".so")
        strict_link = "-Wl,-undefined,error" if sys.platform == "darwin" else "-Wl,-z,defs"
        subprocess.run([os.environ.get("CC", "cc"), "-shared", obj, strict_link,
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
            f.argtypes = [c.POINTER(Word) if kind in SLICES else Word
                          for kind in args]
            f.restype = Word
            self.functions[key] = f

    def call(self, key, *params):
        with ExitStack() as stack:
            return self._invoke(stack, key, params)

    def _invoke(self, stack, key, params):
        args = []
        keep = []
        regions = []
        kinds = self.exports[key]
        require(len(params) == len(kinds), "wrong Vesper argument count")
        for value, kind in zip(params, kinds):
            if kind in SLICES:
                _, size, exclusive = SLICES[kind]
                if exclusive:
                    # Writable shared pages are scoped to the producer. PyBUF_WRITABLE
                    # below excludes an admitted read-only Conduit mapping.
                    require(isinstance(value, (bytearray, mmap.mmap)), "expected a writable native buffer")
                data = _Buffer()
                _acquire(value, c.byref(data), int(exclusive))
                stack.callback(_release, c.byref(data))
                require(exclusive or data.readonly, "expected a read-only byte view")
                n = data.len
                if n:
                    start, end = data.buf, data.buf + n
                    for a, b, mutable in regions:
                        require(end <= a or start >= b or not (mutable or exclusive),
                                "overlapping mutable Vesper borrows")
                    regions.append((start, end, exclusive))
                if size > 1:
                    require(sys.byteorder == "little" and n % size == 0 and
                            (not n or data.buf % size == 0), "unaligned native word slice")
                    n //= size
                header = Words(n, n, data.buf)
                args.append(Words(c.addressof(header), 0, n))
                keep.extend((header, data))
            else:
                require(kind in ("u8", "u16", "u32", "u64") and
                        0 <= value < (1 << int(kind[1:])), "scalar out of range")
                args.append(value)
        return self.functions[key](*args)
