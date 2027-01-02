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
            "remapper": ("bytes", "u64"),
            "remappers": ("bytes", "u64", "word_buffer"),
            "domain": ("word_buffer", "u64", "u64"),
            "interrupts": ("word_buffer", "u64"),
            "window": ("word_buffer", "u64", "u64", "u64"),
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

    def test_direct_dmar(self):
        def route(*scopes, pa=0xfed90000, flags=0, suffix=b"", bdf=40, width=38, ir=1):
            record = struct.pack("<BB10xHHIQ", width, ir, 0, 16+8*len(scopes), flags, pa)
            return self.kernel.call("remapper", table(b"DMAR", record+b"".join(scopes)+suffix), bdf)

        nvme = bytes([1, 8, 0, 0, 0, 0, 5, 0])
        ioapic = bytes([3, 8, 0, 0, 1, 255, 0, 0])
        self.assertEqual(route(ioapic, nvme), 0xfed90000)
        self.assertEqual(route(ioapic, flags=1), 0xfed90000)
        self.assertEqual(route(ioapic), 0)
        self.assertEqual(route(nvme, nvme), 0)
        for i, value in enumerate((2, 7, 1, 1, 1, 2, 32, 8)):
            damaged = bytearray(nvme)
            damaged[i] = value
            self.assertEqual(route(bytes(damaged)), 0)
        for bad in (dict(flags=1), dict(flags=2), dict(flags=65536), dict(pa=1),
                    dict(width=31), dict(ir=0), dict(bdf=41), dict(bdf=65536), dict(suffix=b"\x01\0\x04\0")):
            self.assertEqual(route(nvme, **bad), 0)

    def test_remapping_units(self):
        def endpoint(sid, kind=1, ident=0):
            return bytes((kind, 8, 0, 0, ident, sid >> 8, (sid >> 3) & 31, sid & 7))

        def unit(index, *scopes, flags=0):
            return (struct.pack("<HHIQ", 0, 16+8*len(scopes), flags, address(index))
                    + b"".join(scopes))

        def address(index):
            return 0xfed90000 + index*4096

        def check(records, sid, owner, expected=()):
            raw = table(b"DMAR", bytes((38, 1))+bytes(10)+records)
            registers = bytearray(b"\xaa"*32)
            target = address(owner) if owner is not None else 0
            self.assertEqual(self.kernel.call("remappers", raw, sid, registers), target)
            self.assertEqual(self.kernel.call("remapper", raw, sid), target)
            self.assertEqual(registers, b"\xaa"*32 if not target else
                             b"".join(struct.pack("<Q", address(i)) for i in expected).ljust(32, b"\0"))
            self.assertFalse(self.kernel.call("remappers", raw, sid, bytearray(24)))

        direct = unit(3, endpoint(40))
        catch = unit(1, endpoint(0xff00, 3, 1), flags=1)
        check(direct+catch, 40, 3, [3, 1])
        check(direct+catch, 41, 1, [3, 1])
        check(direct+catch, 0xff00, None)
        for bad in (direct+direct, direct+unit(0, endpoint(40)),
                    unit(0, endpoint(41))+unit(0, endpoint(40)), catch+direct,
                    catch+unit(0, flags=1), direct+unit(0), direct+unit(0, endpoint(41, 2)),
                    direct+unit(0, endpoint(41), flags=0x100),
                    direct+unit(0, endpoint(41, 3, 1))+catch,
                    direct+unit(0, endpoint(42), endpoint(42)),
                    direct+unit(0, endpoint(41), flags=1),
                    direct+b"\x01\x00\x04\x00"+catch, direct+catch+b"\x02\x00\x04\x00",
                    direct+unit(1, *(endpoint(i+100) for i in range(256))),
                    b"".join(unit(i, endpoint(40+i)) for i in range(5))):
            check(bad, 40, None)

        # Permute register order and route holes, explicit functions and
        # the endpoints of the 16-bit requester space with and without
        # a final segment-wide unit.
        rng = random.Random(0x28)
        for _ in range(128):
            order = rng.sample(range(4), rng.randint(2, 4))
            default = rng.choice([order[-1], None])
            groups = order if default is None else order[:-1]
            routes = {}
            records = bytearray()
            for index in groups:
                ids = set(rng.sample(range(65536), rng.randint(2, 18))) - routes.keys()
                routes.update(dict.fromkeys(ids, index))
                records.extend(unit(index, *(endpoint(sid) for sid in ids)))
            if default is not None:
                records.extend(unit(default, flags=1))
            for sid in [0, 0xffff, 40, *rng.sample(list(routes), 2)]:
                check(records, sid, routes.get(sid, default), order)

    def test_interrupts(self):
        ir = bytearray(4096)

        def notify(mode):
            return self.kernel.call("interrupts", ir, mode)

        self.assertFalse(notify(0))
        self.assertFalse(notify(4))
        self.assertFalse(self.kernel.call("interrupts", ir[:32], 1))
        for mode in (1, 2, 3):
            self.assertEqual(notify(mode), 1)
            expected = struct.pack("<QQ", 1 | (224 << 16), 1 << 18 | 0x28)
            if mode > 1:
                expected += struct.pack("<QQ", 1 | (225 << 16), 1 << 18 | 0x28)
            self.assertEqual(ir, expected.ljust(4096, b"\0"))
            self.assertFalse(notify(1))
            for offset in (0, 2, 8, 10, 16, 24, 32, 4095):
                ir[offset] ^= 2
                before = bytes(ir)
                self.assertFalse(notify(0))
                self.assertEqual(ir, before)
                ir[offset] ^= 2
            self.assertEqual(notify(0), 1)
            self.assertEqual(ir, bytes(4096))

    def test_scalable_translation(self):
        for base, queue in ((0x100000, 0x108000), (0x1f8000, 0x100000), (0x120000, 0x1fb000)):
            table = bytearray(32768)
            root = self.kernel.call("domain", table, base, queue)
            self.assertEqual(root, base+16384)
            words = {0: base+4097, 512+40*4: base+8193, 1024: base+12289,
                     1536: root+0x85, 1537: 1, 2048: root+4099,
                     2560: root+8195, 2562: root+12291}

            def check(leaves):
                expected = bytearray(len(table))
                for i, value in (words | leaves).items():
                    struct.pack_into("<Q", expected, 8*i, value)
                self.assertEqual(table, expected)

            def window(mode):
                return self.kernel.call("window", table, root, queue, mode)

            check({})
            self.assertFalse(self.kernel.call("domain", table, base, queue))
            self.assertFalse(window(0))
            self.assertFalse(window(4))
            check({})
            for mode in (1, 2, 3):
                leaves = {}
                for i, access in enumerate((1, 2, 1, 2, 2)):
                    if mode != 1 or i not in (2, 3):
                        leaves[3072+queue//4096+i] = queue+i*4096+access
                if mode != 1:
                    leaves[3584+128] = 0x480000+(2 if mode == 2 else 1)
                self.assertEqual(window(mode), 1)
                self.assertFalse(window(1))
                check(leaves)
                self.assertEqual(window(0), 1)
                self.assertFalse(window(0))
                check({})

    def test_domain_bounds(self):
        for base, queue in ((0, 0x140000), (0x1f9000, 0x140000), (0x100000, 0x1fc000),
                            (0x110000, 0x10c000), (0x110000, 0x117000), (0x110000, 0x110000),
                            (0x110001, 0x180000), (0x110000, 0x180001), (0x180000, 0)):
            t = bytearray(32768)
            self.assertFalse(self.kernel.call("domain", t, base, queue))
            self.assertEqual(t, bytes(len(t)))
        for n in (0, 32760, 32776):
            t = bytearray(n)
            self.assertFalse(self.kernel.call("domain", t, 0x100000, 0x180000))
            self.assertFalse(self.kernel.call("window", t, 0x104000, 0x180000, 2))
            self.assertEqual(t, bytes(n))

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
