"""Check the board-to-task binding on the actual linked console releases."""
from pathlib import Path
import struct
import sys
import unittest

from astral_manifest import mask
from capsule import TARGETS
from capsule_layout import PAYLOAD, PEER
from machine_image import validate, verifier


ARTIFACT = None
if __name__ == "__main__" and len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
    ARTIFACT = Path(sys.argv.pop(1))


def edited(data, at):
    raw = bytearray(data)
    raw[at] ^= 1
    return bytes(raw)


class Machine(unittest.TestCase):
    def test_principals(self):
        for arch, (isa, *_) in TARGETS.items():
            keys = ["Ffi[InitialTask]", "Ffi[Worker]", "SystemBoot", "Clock", "Irq",
                    "VSpace", "CapAdmin", "Mmio", "Ffi[Virt]" if isa == 1 else "Ffi[Board]"]
            for harts in range(6):
                for access in range(4):
                    invalid = not 1 <= harts <= 4 or access > 2 or (isa != 1 and harts != 1)
                    grants = ["Dma", "FsRead"] if access else []
                    if access == 2:
                        grants.append("FsWrite")
                    with self.subTest(arch=arch, harts=harts, access=access):
                        self.assertEqual(verifier().call("authority", isa, harts, access),
                                         0 if invalid else mask(keys+grants))
                        for features in (*range(33), 2**64-1):
                            extra = ["Display", "Dma"] if features & 1 else []
                            if features & 1 and isa != 1:
                                extra.append("Isa")
                            if features & 2:
                                extra.extend(("NetBroker", "Dma"))
                            if features & 8:
                                extra.append("Input")
                            bad_efi = features >= 16 and (isa != 3 or features not in (16, 20))
                            expected = (0 if invalid or bad_efi or features & 9 == 8 else
                                        mask(sorted(set(keys+grants+extra))))
                            self.assertEqual(verifier().call("profile", isa, harts, access, features), expected)
        for isa in (0, 4, 2**64-1):
            self.assertEqual(verifier().call("profile", isa, 1, 0, 1), 0)

    def test_recipe(self):
        from astral_machine import Plan
        from guest_service import reduction
        from service_note import encode
        note = encode(reduction("vscan |>> vrel --sum=length"))
        for arch in ("rv64", "aarch64", "x86_64"):
            for access in range(3):
                serial = Plan(arch, 1, access).encode()
                self.assertEqual(len(serial), 32)
                self.assertEqual(serial[11], 0)
                self.assertEqual(Plan(arch, 1, access, True).encode(), edited(serial, 11))
                self.assertEqual(Plan(arch, 1, access, False, "https://nocturne.invalid").encode()[11], 2)
                self.assertEqual(Plan(arch, 1, access, True, "http://127.0.0.1:8000").encode()[11], 3)
                for display in (False, True):
                    for site in (None, "https://nocturne.invalid"):
                        base = Plan(arch, 1, access, display, site)
                        worker = Plan(arch, 1, access, display, site, note)
                        self.assertEqual(worker.encode()[11], base.encode()[11] | 4)
                        self.assertEqual(worker.mask, base.mask)
                        for original in (base, worker):
                            keys = Plan(arch, 1, access, display, site, original.service, keyboard=True)
                            if not display:
                                self.assertRaises(ValueError, keys.encode)
                            else:
                                self.assertEqual(keys.encode()[11], original.encode()[11] | 8)
                                self.assertEqual(keys.mask ^ original.mask, mask(["Input"]))
        for bad in (0, 1, None, "yes"):
            self.assertRaises(ValueError, Plan("rv64", 1, 0, True, keyboard=bad).encode)
        for bad in (False, 1, "", b"", b"x", note[:-1], note+b"x", bytearray(note)):
            self.assertRaises(ValueError, Plan("rv64", 1, 1, service=bad).encode)
        for bad in ("", "http://nocturne.invalid", "https://nocturne.invalid/", "https://nocturne.invalid/a",
                    "https://nocturne.invalid:443", "https://me@nocturne.invalid", "https://NOCTURNE.invalid",
                    "https://192.168.1.1", 1, b"https://nocturne.invalid"):
            with self.subTest(origin=bad):
                self.assertRaises((ValueError, PermissionError), Plan("rv64", 1, 1, False, bad).encode)
        for bad in (0, 1, 2, b"1", None):
            self.assertRaises(ValueError, Plan("rv64", 1, 1, bad).encode)

    @unittest.skipUnless(ARTIFACT, "supply the console image directory")
    def test_binding(self):
        for arch in TARGETS:
            folder = ARTIFACT/arch
            board, client, worker = ((folder/(n+".elf")).read_bytes() for n in ("board", "user", "worker"))
            flat = (folder/"board.bin").read_bytes() if arch == "x86_64" else b""
            text, = struct.unpack_from("<Q", board, 64+32)
            start, = struct.unpack_from("<Q", board, 64+3*56+8)
            with self.subTest(arch=arch):
                self.assertEqual(validate(arch, board, client, worker, flat), text)
                self.assertRaises(ValueError, validate, arch, board, worker, client, flat)
                self.assertRaises(ValueError, validate, arch, board, client[:96], worker, flat)
                self.assertRaises(ValueError, validate, arch, board, client, edited(worker, 4097), flat)
                self.assertRaises(ValueError, validate, arch, board[:start+PEER+PAYLOAD-1],
                                  client, worker, flat)
                for offset in (0, 18, 24, 32, 56, 64+4, 64+8, 64+24, 64+56+4, 64+112+16,
                               64+168+32, start+12, start+PAYLOAD-1, start+PAYLOAD, start+PEER-1,
                               start+PEER, start+PEER+PAYLOAD-1):
                    with self.subTest(offset=offset):
                        self.assertRaises(ValueError, validate, arch, edited(board, offset),
                                          client, worker, flat)
                if flat:
                    for offset in (0, 4, 12, 24, 0x100000, 0x200000, len(flat)-1):
                        self.assertRaises(ValueError, validate, arch, board, client, worker, edited(flat, offset))
                else:
                    self.assertRaises(ValueError, validate, arch, board, client, worker, b"unexpected")
                for variant in ("board-16k", "board-la57"):
                    path = folder/(variant+".elf")
                    if not path.exists():
                        continue
                    extra = path.read_bytes()
                    raw = path.with_suffix(".bin").read_bytes() if flat else b""
                    self.assertGreater(validate(arch, extra, client, worker, raw), 0)
                    self.assertRaises(ValueError, validate, arch, extra, client, edited(worker, 4097), raw)
                    if raw:
                        self.assertRaises(ValueError, validate, arch, extra, client, worker, flat)
                for name in ("volume-ro", "volume-rw"):
                    disk = (folder/(name+".elf")).read_bytes()
                    multiboot = (folder/(name+".bin")).read_bytes() if flat else b""
                    self.assertGreater(validate(arch, disk, client, worker, multiboot), 0)
                    if flat:
                        self.assertRaises(ValueError, validate, arch, disk, client, worker, flat)


if __name__ == "__main__":
    unittest.main(verbosity=2)
