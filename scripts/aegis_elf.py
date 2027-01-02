"""Tier 1. Boot a stopped Linux process and its Nocturne supervisor."""
from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
from tempfile import TemporaryDirectory, mkdtemp

from aegis_vm import Result, TARGET
from astral_manifest import check
from boot_abi import check_manifests
from capsule import ABI, TARGETS, capsule, pair
from capsule_layout import ENTRY, MAX_TEXT, PAYLOAD, PEER, peer_base
from castore import canonical
from console_boot import RETIRED, command
import local_library
from native import compile_object
import ports
import rv64
from rv64 import ROOT, SPLASH

DATA = ROOT/"aegis/data"
SIGNATURE = {"dispatch": ["word_buffer", "words", "bytes", "bytes", "bytes", "buffer", "buffer", "buffer"]}
BANNER = b"\nNOC-SENTRY-1\0"
MARK = b"NOC-SENTRY-DATA1"
RESERVED = 120 << 10


@dataclass(frozen=True)
class Plan:
    entry: int
    text: int
    brk: int
    phdr: int
    phnum: int
    payload: bytes
    program: int = 0
    loader_seal: int = 0
    program_seal: int = 0


@lru_cache(maxsize=1)
def checker():
    return local_library.load("aegis/elf", "linuxelf", {
        "layout": ["u8", "u64", "bytes", "word_buffer"],
        "pair": ["u8", "u64", "bytes", "bytes", "word_buffer"],
    }, ("astral", "nucleus"))


def layout(arch, raw, *, arm16=False):
    words = bytearray(53*8)
    count = checker().call("layout", TARGETS[arch][0], 16384 if arm16 else 4096, raw, words)
    check(0 < count <= 16, "unsupported static Linux ELF or task layout")
    payload = bytearray(PAYLOAD)
    for i in range(count):
        offset, dest, size = struct.unpack_from("<3Q", words, 40+i*24)
        check(dest+size <= PAYLOAD and offset+size <= len(raw))
        payload[dest:dest+size] = raw[offset:offset+size]
    return Plan(*struct.unpack_from("<5Q", words), bytes(payload))


def dynamic_layout(arch, raw, loader, *, arm16=False):
    words = bytearray(104*8)
    result = checker().call("pair", TARGETS[arch][0], 16384 if arm16 else 4096, raw, loader, words)
    first, count = divmod(result, 256)
    check(0 < first <= 16 and first < count <= first+16, "unsupported musl interpreter or PIE layout")
    payload = bytearray(PAYLOAD)
    for i in range(count):
        offset, dest, size = struct.unpack_from("<3Q", words, 64+i*24)
        image = loader if i < first else raw
        start, end = (0, MAX_TEXT) if i < first else (MAX_TEXT, PAYLOAD)
        check(start <= dest <= end and dest+size <= end and offset+size <= len(image))
        payload[dest:dest+size] = image[offset:offset+size]
    return Plan(*struct.unpack_from("<5Q", words), bytes(payload), *struct.unpack_from("<3Q", words, 40))


def permitted(image, cwd, name, uid, gid, need):
    # Guest names are inert byte keys. Only canonical directories and a
    # regular file can designate pages in the peer or its file grants.
    check(cwd.startswith(b"/"))
    if cwd != b"/":
        parent = image.entries.get(canonical(cwd[1:]))
        check(parent and stat.S_ISDIR(parent.mode), "no such guest working directory")
    prefix = b"" if cwd == b"/" else cwd[1:]+b"/"
    key = canonical(name[1:] if name.startswith(b"/") else prefix+name)
    pieces = key.split(b"/")
    for depth in range(1, len(pieces)+1):
        item = image.entries.get(b"/".join(pieces[:depth]))
        check(item, "guest file not found")
        bits = item.mode >> (6 if uid == item.uid else 3 if gid == item.gid else 0)
        final = depth == len(pieces)
        check(bits & (need if final else 1) and (stat.S_ISREG(item.mode) if final
              else stat.S_ISDIR(item.mode)), "guest file access denied")
    return key, item


def executable(image, cwd, name, uid, gid):
    key, item = permitted(image, cwd, name, uid, gid, 1)
    check(item.size <= 4 << 20, "executable exceeds 4 MiB")
    return image.file(key)


def grant_files(image, names, cwd, uid, gid, budget):
    if not names and cwd == b"/":
        return b""
    check(len(names) <= 16 and len(set(names)) == len(names), "expected up to 16 distinct file grants")
    prefix = cwd if cwd == b"/" else cwd+b"/"
    packet = bytearray(struct.pack("<I", len(prefix))+prefix)
    check(len(prefix) <= 4096 and len(packet) <= budget, "working directory exceeds the launch budget")
    for name in names:
        check(name.startswith("/"), "grant an absolute guest path")
        raw = name.encode()
        key, item = permitted(image, cwd, raw, uid, gid, 4)
        check(len(raw) <= 4095 and len(packet)+20+len(raw)+item.size <= budget,
              "file grants exceed the launch budget")
        packet.extend(struct.pack("<5I", len(raw), item.size, item.mode, item.uid, item.gid))
        packet.extend(raw)
        packet.extend(image.read(key, 0, item.size))
    return bytes(packet)


def stack(plan, raw, argv, env, name, uid, gid, pagesize, seed=None):
    area = bytearray()

    def push(data):
        area[:0] = data
        return peer_base(plan.text)+PEER-len(area)

    values = [push(v+b"\0") for v in argv]
    environ = [push(v+b"\0") for v in env]
    path = push(name+b"\0")
    random = push(os.urandom(16) if seed is None else seed)
    push(bytes((-len(area)) % 8))
    phdr = plan.phdr or push(raw[64:64+56*plan.phnum])
    base = ENTRY if plan.program else 0
    aux = [3, phdr, 4, 56, 5, plan.phnum, 6, pagesize, 7, base, 9, plan.program or plan.entry, 11, uid, 12, uid,
           13, gid, 14, gid, 17, 100, 23, 0, 25, random, 31, path, 0, 0]
    words = [len(argv), *values, 0, *environ, 0, *aux]
    push(bytes((-len(area)-8*len(words)) % 16))
    push(struct.pack(f"<{len(words)}Q", *words))
    check(0 < len(area) <= 98304 and len(area) % 16 == 0, "initial Linux stack too large")
    return bytes(area)


def prepare(image, args, entry, stdin, *, arm16=False, files=(), trace=None):
    check(image.tier == 1 and (not arm16 or image.arch == "aarch64"), "wrong Linux personality")
    check(len(stdin) <= 65536, "Tier 1 input exceeds 64 KiB")
    arch = TARGET[image.arch][0]
    control = image.control(args, entry=entry)
    uid, gid, argc, envc, _ = struct.unpack_from("<5I", control)
    cwd, name, *strings = control[20:-1].split(b"\0")
    cwd = cwd.rstrip(b"/") or b"/"
    check(len(strings) == argc+envc and argc)
    raw = executable(image, cwd, name, uid, gid)
    if raw[16:18] == b"\x03\0":
        # Only a fixed regular file inside this signed generation.
        # The Vesper checker independently verifies the PT_INTERP bytes.
        path = f"/lib/ld-musl-{arch}.so.1".encode("ascii")
        plan = dynamic_layout(arch, raw, executable(image, cwd, path, uid, gid), arm16=arm16)
    else:
        plan = layout(arch, raw, arm16=arm16)
    initial = stack(plan, raw, strings[:argc], strings[argc:], name, uid, gid,
                    16384 if arm16 else 4096, trace.seed if trace else None)
    grants = grant_files(image, files, cwd, uid, gid, 65536-len(stdin))
    head = struct.pack("<11Q", TARGETS[arch][0], uid, gid, image.fuel, plan.text,
                       len(initial), len(stdin)+len(grants), plan.brk, len(grants),
                       16384 if arm16 else 4096, int(trace is not None))
    if plan.program:
        head += struct.pack("<2Q", plan.loader_seal, plan.program_seal)
    check(len(head)+len(initial)+len(stdin)+len(grants) <= RESERVED, "launch data exceeds 120 KiB")
    profile = head+initial+stdin+grants
    if trace is not None:
        trace.bind(image.pkg.manifest.root, profile)
    return arch, plan, profile


def compile_pair(work, arch):
    target = TARGETS[arch][1]+"-unknown-linux-gnu"
    compile_object(ROOT/"aegis/sentry", work, "sentry", SIGNATURE, target, quiet=True)
    if arch == "riscv64":
        rv64.compile_nucleus(work, quiet=True)
    else:
        ports.compile_board(work, arch, quiet=True)
    check_manifests(work, arch, ["rv64" if arch == "riscv64" else "board"])


def populate(path, arch, plan, profile, loader, size):
    # The board linkers just audited all four PT_LOAD entries. Compare
    # the entire final task segment before filling either fixed slot.
    kernel = path/("board.bin" if arch == "x86_64" else "board.elf")
    binary = bytearray(kernel.read_bytes())
    if arch == "x86_64":
        _, base, start = ports.LAYOUTS[arch]
        first = start-base
    else:
        directory, = struct.unpack_from("<Q", binary, 32)
        first, = struct.unpack_from("<Q", binary, directory+3*56+8)
    user = (path/"user.bin").read_bytes()
    check(len(user) == len(plan.payload) == PAYLOAD and len(profile) <= RESERVED
          and binary[first:first+PEER+PAYLOAD] == user+bytes(PEER), "stale board payload")
    # Only the sentry's read-only constants may hold the launch frame.
    # Re-admit the final ELF against the same policy as the template.
    elf = bytearray((path/"user.elf").read_bytes())
    offset, = struct.unpack_from("<Q", elf, 64+56+8)
    length, = struct.unpack_from("<Q", elf, 64+56+32)
    at = user.find(MARK, MAX_TEXT, MAX_TEXT+length)
    check(at >= MAX_TEXT and at+RESERVED <= MAX_TEXT+length
          and user[at:at+RESERVED] == MARK+bytes(RESERVED-len(MARK))
          and elf[offset:offset+length] == user[MAX_TEXT:MAX_TEXT+length],
          "unbound launch slot")
    pos = offset+at-MAX_TEXT
    elf[pos:pos+len(profile)] = profile
    check(loader.call("capsule", TARGETS[arch][0], bytes(elf)) == size, "sentry rejected")
    binary[first+at:first+at+len(profile)] = profile
    binary[first+PEER:first+PEER+PAYLOAD] = plan.payload
    kernel.write_bytes(binary)
    return kernel


def link(objects, arch, plan, profile, *, arm16=False):
    work = Path(mkdtemp(dir=objects))
    loader = local_library.load("astral/loader", "check", {"capsule": ["u64", "bytes"]},
                                ("astral", "nucleus"))
    _, size = capsule(work, arch, objects/"sentry.o", loader,
                      [ABI/"runtime.c", DATA/"sentry.c", DATA/"launch.S"], name="user")
    (work/"worker.bin").write_bytes(bytes(PAYLOAD))
    init = pair(work)
    kernel = work/"board.elf"
    if arch == "riscv64":
        shutil.copyfile(objects/"rv64.o", work/"rv64.o")
        rv64.link(work, 1, init, kernel, text=size, peer=plan.text, reflect=plan.entry)
    else:
        ports.link(work, arch, kernel, objects/"board.o", False, init, size, plan.text,
                   arm16=arm16, reflect=plan.entry)
    return populate(work, arch, plan, profile, loader, size)


def parse(serial, fuel, trace=None):
    splash = SPLASH.read_bytes()
    at = serial.find(b"\nNOC-", len(splash))
    check(serial.startswith(splash) and at >= 0, "missing sentry result")
    if trace is not None:
        from aegis_chronicle import CALL, TAG, THREAD_CALL, THREAD_TAG
        while serial.startswith((TAG, THREAD_TAG), at):
            threaded = serial.startswith(THREAD_TAG, at)
            record, tag = (THREAD_CALL, THREAD_TAG) if threaded else (CALL, TAG)
            at += len(tag)
            trace.step(serial[at:at+record.size], threaded=threaded)
            at += record.size
    check(serial.startswith(BANNER, at), "unexpected sentry record")
    body = serial[at+len(BANNER):]
    check(len(body) >= 16, "missing sentry result")
    status, out, err, calls = struct.unpack_from("<4I", body)
    check(status <= 255 and out <= 32768 and err <= 32768 and 0 < calls <= fuel
          and body[16+out+err:] == RETIRED, "incomplete sentry result")
    result = Result(status, body[16:16+out], body[16+out:16+out+err])
    if trace is not None:
        trace.finish(result, calls)
    return result


def execute(arch, kernel, timeout, fuel, trace=None):
    check(0 < timeout <= 300, "invalid guest timeout")
    result = subprocess.run(command(arch, kernel, 1), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            timeout=timeout)
    check(result.returncode == (33 if arch == "x86_64" else 0), "sentry or guest faulted")
    return parse(result.stdout, fuel, trace)


def run(image, args=(), *, stdin=b"", entry=None, timeout=45, arm16=False, files=(), trace=None):
    arch, plan, profile = prepare(image, args, entry, stdin, arm16=arm16, files=files, trace=trace)
    with TemporaryDirectory(prefix="sentry-") as tmp:
        work = Path(tmp)
        compile_pair(work, arch)
        kernel = link(work, arch, plan, profile, arm16=arm16)
        return execute(arch, kernel, timeout, image.fuel, trace)
