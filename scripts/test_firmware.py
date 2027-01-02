"""Firmware records at the native byte boundary, without firmware pointers."""
import random
import struct
import unittest

import local_library


def descriptor(base, pages, kind=7, flags=15, stride=48):
    return struct.pack("<II4Q", kind, 0, base, 0, pages, flags).ljust(stride, b"\xff")


def extent(base, length, kind, shift=12):
    return struct.pack("<QQIH2x", base, length, kind, shift)


def fixup(data, slot):
    data[slot] = 0
    data[slot] = -sum(data) & 255
    return bytes(data)


def table(sig, records):
    header = struct.pack("<4sIBB26x", sig, 36+len(records), 1, 0)
    return fixup(bytearray(header+records), 9)


class Handoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kernel = local_library.load("nucleus/firmware", "boot", {
            "uefi": ("bytes", "u64", "buffer"),
            "ecam": ("bytes", "u64", "u64"),
            "covers": ("bytes", "u64", "u64", "u64", "u64"),
            "acpi": ("bytes", "u64")})

    def convert(self, data, stride=48, capacity=24576):
        result = bytearray(b"\x55"*capacity)
        n = self.kernel.call("uefi", data, stride, result)
        if n:
            self.assertEqual(n, len(data)//stride*24)
            self.assertEqual(result[n:], b"\x55"*(capacity-n))
        return bytes(result[:n])

    def test_stride_and_attributes(self):
        kinds = [(7, 15, 1), (1, 0, 2), (2, 0, 2), (9, 15, 2), (10, 0, 2),
                 (11, 0, 3), (12, 0, 3), (16, 0, 2), (0xffffffff, 0, 2)]
        kinds.extend((7, 1 << bit, 2) for bit in (12, 13, 15, 17, 18, 63))
        for stride in (40, 48, 56, 128, 256):
            rows, expected = [], []
            for i, (code, attrs, kind) in enumerate(kinds):
                rows.append(descriptor(i*0x2000, 2, code, attrs, stride))
                expected.append(extent(i*0x2000, 0x2000, kind))
            random.Random(stride).shuffle(rows)
            self.assertEqual(self.convert(b"".join(rows), stride), b"".join(expected))

    def test_refuse_maps(self):
        a = descriptor(0x4000, 8)
        b = descriptor(0x9000, 1)
        for data in (b"", a[:-1], a+b, b+a, a+a, descriptor(1, 1), descriptor(0, 0),
                     descriptor(0, 1 << 52), descriptor((1 << 52)-4096, 2),
                     b"".join(descriptor(i*4096, 1) for i in range(1025))):
            self.assertFalse(self.convert(data))
        for stride in (0, 24, 39, 42, 264, 2**64-1):
            self.assertFalse(self.convert(a, stride))
        self.assertFalse(self.convert(a, capacity=23))
        valid = b"".join(descriptor(i*4096, 1) for i in range(1024))
        self.assertEqual(len(self.convert(valid)), 24576)

    def test_coverage(self):
        def check(data, *, shift=12, base=0x4000, size=0x4000, kind=1):
            return self.kernel.call("covers", data, shift, base, size, kind)
        a = extent(0x4000, 0x2000, 1)
        b = extent(0x6000, 0x2000, 1)
        m4 = extent(0x4000, 0x4000, 1, 14)
        self.assertEqual(check(a+b), 1)
        self.assertEqual(check(m4, shift=14), 1)
        for n in (0, 4096, 8192, 12288):
            self.assertFalse(check(m4, shift=14, size=n))
        for invalid in (a, b, b+a, m4, a+b+b, a+b+b"\0", a+b[:-1]+b"!",
                        a+extent(0x6000, 0x2000, 2), a+extent(0x7000, 8192, 1),
                        a+b+extent(0x8000, 4096, 0), a+b+extent(0x8000, 4096, 5)):
            self.assertFalse(check(invalid))
        for base in (1, 0x4001, 2**64-4096):
            self.assertFalse(check(a+b, base=base))

    def test_ecam(self):
        def slot(pa, segment, start, end):
            return struct.pack("<QHBBI", pa, segment, start, end, 0)

        def lookup(*items, segment=1, bdf=0x220b):
            mcfg = table(b"MCFG", bytes(8)+b"".join(items))
            return self.kernel.call("ecam", mcfg, segment, bdf)

        lo = slot(0xc0000000, 1, 0x10, 0x22)
        hi = slot(0xc0000000, 1, 0x23, 0xff)
        self.assertEqual(lookup(hi, lo), 0xc220b000)
        self.assertEqual(lookup(lo, hi, bdf=0xffff), 0xcffff000)
        self.assertEqual(lookup(lo, hi, bdf=0x1000), 0xc1000000)
        for duplicate in (lo, slot(0xc0000000, 4, 0x10, 0x10),
                          slot(0xd0000000, 1, 0x22, 0x30),
                          slot(2**52-2**20, 5, 0, 1)):
            self.assertEqual(lookup(lo, duplicate), 0)
        for segment, bdf in ((2, 0x220b), (1, 0xfff), (1, 65536), (65537, 0x220b)):
            self.assertEqual(lookup(lo, hi, segment=segment, bdf=bdf), 0)
        damaged = bytearray(table(b"MCFG", bytes(8)+lo))
        damaged[45] ^= 1
        self.assertEqual(self.kernel.call("ecam", bytes(damaged), 1, 0x220b), 0)

    def acpi(self, data):
        sig = 0 if data[:4] == b"RSD " else int.from_bytes(data[:4], "little")
        return self.kernel.call("acpi", data, sig)

    def test_tables(self):
        root = bytearray(struct.pack("<8sB6sBI IQB3x", b"RSD PTR ", 0, b"TABLES", 2, 0, 36, 0x4000, 0))
        root[8] = -sum(root[:20]) & 255
        rsdp = fixup(root, 32)
        cpus = bytes(8)+struct.pack("<4BI", 0, 8, 0, 1, 1)+struct.pack("<BBHIII", 9, 16, 0, 2, 1, 3)
        cpus += struct.pack("<4BI", 0, 8, 0, 4, 2)
        windows = bytes(8)+struct.pack("<QHBBI", 0xe0000000, 0, 0, 255, 0)
        units = bytes(12)+struct.pack("<HHIQ", 0, 16, 1, 0xfed90000)
        for raw, count in ((rsdp, 0x4000), (table(b"XSDT", bytes(24)), 3),
                           (table(b"APIC", cpus), 2), (table(b"MCFG", windows), 1),
                           (table(b"DMAR", units), 1)):
            self.assertEqual(self.acpi(raw), count)
            self.assertEqual(self.acpi(raw[:-1]), 0)
            self.assertEqual(self.acpi(raw[:-1]+bytes([raw[-1] ^ 4])), 0)
        root[10] ^= 1
        self.assertEqual(self.acpi(fixup(root, 32)), 0)
        for bad in (table(b"APIC", cpus+bytes(2)), table(b"DMAR", units+bytes(4)),
                    table(b"DMAR", units[:-1]), table(b"XSDT", bytes(7)),
                    table(b"MCFG", windows[:-1]), table(b"MCFG", windows[:8]+bytes(16))):
            self.assertFalse(self.acpi(bad))


if __name__ == "__main__":
    unittest.main(verbosity=2)
