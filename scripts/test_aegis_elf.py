"""Exercise the Linux ABI in real emulators, with a signed Tier 1 fixture."""
from pathlib import Path
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest

import aegis_elf as sentry
from aegis_chronicle import CALL, SOURCE, TAG, THREAD_CALL, THREAD_TAG, Session
from aegis_image import Image
from aegis_unpack import Unpacker
from aegis_vm import Result, TARGET
from astral_store import Store
from capsule import TARGETS
from chronicle import Diverged, Op, Trace
from rv64 import ROOT, zig
from test_aegis_vm import fixture


def program(work, arch):
    objects = []
    for source in ("start.S", "linux.c"):
        obj = work/(source+".o")
        subprocess.run([*zig(), "cc", "-target", arch+"-linux-gnu", "-Oz", "-g0",
                        "-nostdlib", "-fno-stack-protector", "-ffreestanding", "-fno-pic", "-c",
                        ROOT/"tests/aegis-linux"/source, "-o", obj], check=True)
        objects.append(obj)
    elf = work/"linux"
    subprocess.run([*zig(), "ld.lld", "-m", TARGETS[arch][2], "-static", "--no-relax",
                    "-T", sentry.DATA/"linux.ld", "-z", "max-page-size=16384", *objects, "-o", elf],
                   check=True)
    return elf


class Linux(unittest.TestCase):
    def test_thread_trace(self):
        head = sentry.SPLASH.read_bytes()+b"boot\n"
        end = sentry.BANNER+struct.pack("<4I", 0, 0, 0, 2)+sentry.RETIRED
        def packet(before, after, phase):
            return THREAD_TAG+THREAD_CALL.pack(56, 0, 0, 0, 0, 0, 0, 2, 1000, before, after, phase, 0)
        def check(raw):
            log = Session()
            log.bind(bytes(32), b"inputs")
            return sentry.parse(head+raw+end, 2, log)
        spawn = packet(1, 2, 0)
        self.assertEqual(check(spawn+packet(2, 0, 3)), Result(0, b"", b""))
        for suffix in [packet(1, 0, 3), packet(2, 1, 0), packet(2, 0, 0),
                       packet(2, 0, 3)[:-1], TAG+bytes(CALL.size)]:
            with self.assertRaises(ValueError):
                check(spawn+suffix)

    def test_trace(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"guest.ncr"
            session = Session()
            session.bind(bytes(32), b"inputs")
            tag = sentry.SPLASH.read_bytes()+b"boot\n"+TAG
            call = CALL.pack(1, 2, 3, 4, 5, 6, 7, 42, 1000)
            # Neither user bytes nor a register containing a magic sequence
            # can create a new event or terminate a recording.
            call = sentry.BANNER+call[len(sentry.BANNER):]
            end = sentry.BANNER+struct.pack("<4I", 0, len(TAG), 0, 1)+TAG+sentry.RETIRED
            expected = Result(0, TAG, b"")
            self.assertEqual(sentry.parse(tag+call+end, 1, session), expected)
            session.write(path)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                session.write(path)
            with self.assertRaises(ValueError):
                Session.load(path, "00"*32)
            for changed in (call[:-1]+b"x", b"x"+call[1:]):
                replay = Session.load(path, session.root.hex())
                replay.bind(bytes(32), b"inputs")
                with self.assertRaises(Diverged) as caught:
                    sentry.parse(tag+changed+end, 1, replay)
                self.assertEqual(caught.exception.tick, 2)
            replay = Session.load(path, session.root.hex())
            replay.bind(bytes(32), b"inputs")
            with self.assertRaises(Diverged):
                sentry.parse(tag+call+end.replace(TAG, b"z"*len(TAG)), 1, replay)
            for fragment in (tag, tag+call, tag+call[:-1]+end, tag+call+TAG+call+end):
                fresh = Session()
                fresh.bind(bytes(32), b"inputs")
                with self.assertRaises(ValueError):
                    sentry.parse(fragment, 2, fresh)
                with self.assertRaises(ValueError):
                    fresh.write(Path(tmp)/"bad.ncr")
            self.assertFalse((Path(tmp)/"bad.ncr").exists())

    def test_malformed(self):
        with TemporaryDirectory() as tmp:
            raw = program(Path(tmp), "x86_64").read_bytes()
        self.assertGreater(sentry.layout("x86_64", raw).entry, 0x400000)
        for off, fmt, value in ((0, "B", 1), (4, "B", 1), (5, "B", 2), (16, "H", 3), (18, "H", 183),
                                (24, "Q", 0x520000), (56, "H", 17), (64, "I", 3), (68, "I", 7),
                                (72, "Q", 2**64-1), (96, "Q", len(raw)+1), (104, "Q", 0x100001),
                                (112, "Q", 3), (120, "I", 2), (136, "Q", 0x400000),
                                (236, "I", 7)):
            with self.subTest(off=off):
                bad = bytearray(raw)
                struct.pack_into("<"+fmt, bad, off, value)
                with self.assertRaises(ValueError):
                    sentry.layout("x86_64", bytes(bad))
        for end in (0, 64, 119, 288):
            with self.assertRaises(ValueError):
                sentry.layout("x86_64", raw[:end])

    def check_arch(self, name, unpacker):
        arch = TARGET[name][0]
        work = Path(self.enterContext(TemporaryDirectory()))
        elf = program(work, arch)
        raw = elf.read_bytes()
        root = fixture(work, unpacker, name, raw, tier=1, user="guest:team",
                       extra=(("etc/locked", b"private", 0o600),))
        payload = b"\0\n"+bytes(range(96))
        expected = Result(37, b"hello World"+payload, b"done\n")
        if shutil.which("qemu-"+arch):
            actual = subprocess.run(["qemu-"+arch, elf, "World"], input=payload, capture_output=True,
                                    timeout=10)
            self.assertEqual(Result(actual.returncode, actual.stdout, actual.stderr), expected)
        with Store(work/"store") as store:
            img = Image(store, root.hex(), tiers=1)
            with self.assertRaises(ValueError):
                Image(store, root.hex(), tiers=2)
            with self.assertRaises(ValueError):
                sentry.prepare(img, [], "/bin/sh", b"")
            for bad in (["/etc/locked"], ["/bin/sh"], ["../etc/passwd"], ["/etc"],
                        ["/etc/passwd", "/etc/passwd"]):
                with self.assertRaises(ValueError):
                    sentry.prepare(img, ["read"], None, b"", files=bad)
            sentry.compile_pair(work, arch)
            for large in ([False, True] if arch == "aarch64" else [False]):
                with self.subTest(arch=arch, threads=True, arm16=large):
                    path = work/f"threads-{large}.ncr"
                    session = Session()
                    for replayed in [False, True]:
                        if replayed:
                            session = Session.load(path, session.root.hex())
                        _, plan, profile = sentry.prepare(img, ["threads"], None, b"", arm16=large,
                                                          trace=session)
                        board = sentry.link(work, arch, plan, profile, arm16=large)
                        self.assertEqual(sentry.execute(arch, board, 10, img.fuel, session),
                                         Result(0, b"child\n"*3, b""))
                        self.assertTrue(session.threaded)
                        if not replayed:
                            session.write(path)
                            calls = Trace.load(SOURCE, path.read_bytes(), session.root).events[1:-1]
                            tids = {struct.unpack_from("<Q", e.request, 56)[0]
                                    for e in calls if len(e.request) == 64}
                            self.assertEqual(tids, {1, 2, 3, 4})
                with self.subTest(arch=arch, uring=True, arm16=large):
                    packet = b"ring\0data"
                    _, plan, profile = sentry.prepare(img, ["uring"], None, packet, arm16=large)
                    board = sentry.link(work, arch, plan, profile, arm16=large)
                    self.assertEqual(sentry.execute(arch, board, 10, img.fuel), Result(0, packet, b""))
            _, plan, profile = sentry.prepare(img, ["read"], None, b"", files=["/etc/passwd"])
            board = sentry.link(work, arch, plan, profile)
            self.assertEqual(sentry.execute(arch, board, 10, img.fuel), Result(0, b"1234", b""))
            log = work/"guest.ncr"
            recording = Session()
            _, plan, profile = sentry.prepare(img, ["World"], None, payload, trace=recording)
            board = sentry.link(work, arch, plan, profile)
            self.assertEqual(sentry.execute(arch, board, 10, img.fuel, recording), expected)
            recording.write(log)
            events = Trace.load(SOURCE, log.read_bytes(), recording.root).events
            self.assertEqual(len(events), recording.count+2)
            self.assertEqual(events[-1].op, Op.ASSERT)
            trap = events[1]
            self.assertEqual(trap.capsule, 2)
            self.assertEqual(struct.unpack("<7Q", trap.request),
                             (9 if arch == "x86_64" else 222, 0, 4096, 3, 34, 2**64-1, 0))
            self.assertEqual(struct.unpack("<2Q", trap.reply), (0x540000, 1000))
            replay = Session.load(log, recording.root.hex())
            with self.assertRaises(Diverged):
                sentry.prepare(img, ["World"], None, payload+b"x", trace=replay)
            replay = Session.load(log, recording.root.hex())
            _, plan, again = sentry.prepare(img, ["World"], None, payload, trace=replay)
            self.assertEqual(profile, again)
            board = sentry.link(work, arch, plan, again)
            self.assertEqual(sentry.execute(arch, board, 10, img.fuel, replay), expected)
            self.assertEqual(replay.root, recording.root)
            for arg in ("World", "policy", "fault"):
                with self.subTest(arch=arch, arg=arg):
                    _, plan, profile = sentry.prepare(img, [arg], None, payload)
                    board = sentry.link(work, arch, plan, profile)
                    if arg == "fault":
                        with self.assertRaises(ValueError):
                            sentry.execute(arch, board, 10, img.fuel)
                        continue
                    result = sentry.execute(arch, board, 10, img.fuel)
                    self.assertEqual(result, expected if arg == "World" else Result(0, b"", b""))
                    if arg == "World" and arch == "aarch64":
                        _, plan, profile = sentry.prepare(img, [arg], None, payload, arm16=True)
                        board = sentry.link(work, arch, plan, profile, arm16=True)
                        self.assertEqual(sentry.execute(arch, board, 10, img.fuel), expected)
        if arch == "x86_64":
            cmd = [ROOT/"bin/aegis", "run", "--store", work/"store", "1", "--stdin",
                   "--replay", log, "--root", recording.root.hex(), "--", "World"]
            bad = subprocess.run(cmd, input=payload+b"x", capture_output=True, timeout=45)
            self.assertEqual((bad.returncode, bad.stdout), (125, b""))
            self.assertIn(b"diverged at effect 1", bad.stderr)

    def test_boards(self):
        with Unpacker() as guest:
            for arch in TARGET:
                with self.subTest(arch=arch):
                    self.check_arch(arch, guest)


if __name__ == "__main__":
    unittest.main(verbosity=2)
