"""A scripted R535 peer for a dedicated AD102 compute channel.

Each instance models one group, a 1 MiB VRAM allocation, one private GPU
VA space and a single host-to-device page. Firmware staging and the BAR
are separate driver grants. No host PCI device or CUDA service is opened.
"""
from functools import reduce
from operator import xor
from struct import pack, pack_into, unpack, unpack_from

from astral_firmware import Window
from nv_ad102 import CHANNEL, COPY, COMPUTE, PAGE, Channel, engine, words

BASE = 0x1000000000
BAR = 32 << 30
WPR = (24 << 30)-(256 << 20)
GROUP = 0x27
# Application handles, engine and private addresses, from the issuer.
OBJECTS = (0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 1, 0x8000, 0x10000, 0x20000, 0x80000, PAGE)
ARENA = 0x510002000
FRAME = 0x400000
CLASSES = (CHANNEL, COPY, COMPUTE)


def check(value):
    if not value:
        raise OSError("unexpected AD102 transaction")


class Port:
    def __init__(self, owner):
        self.owner = (0x100, *owner)
        self.page = bytearray(PAGE)
        self.remapped = self.blocked = False
        pack_into("<8I", self.page, 0, 0x268410de, 0xa5100103, 0x030000a1, 0x00800000,
                  0x92000000, 0xc000000c, 0, 0xb000000c)
        pack_into("<I", self.page, 0x100, 0x18010001)
        pack_into("<5I", self.page, 0x180, 0x00010015, 0x400, 0x643, 0x81000, 0x801)

    def resources(self):
        return (*self.owner, BASE, BASE+BAR)

    def snapshot(self, bdf):
        check(bdf == self.owner[0] and not self.blocked)
        return bytes(self.page)

    def read(self, addr):
        return unpack_from("<I", self.page, addr)[0]

    def write(self, bdf, offset, width, value):
        check(bdf == self.owner[0] and not self.blocked)
        if offset == 4:
            check(width == 2 and (not value & 4 or self.remapped))
            pack_into("<H", self.page, 4, value)
        else:
            check(width == 4 and offset in (0x14, 0x18, 0x190) and not self.read(4) & 7)
            pack_into("<I", self.page, offset, value)
            if offset == 0x190:
                pack_into("<II", self.page, 0x14, 12, self.read(0x18) & ~7)

    def remap(self, owner):
        check(owner == self.owner and self.read(4) & 7 == 2 and not self.remapped)
        check(self.read(0x190) == 0xf01 and self.read(0x18) << 32 == BASE and self.read(0x14) == 12)
        self.remapped = True
        return owner

    def quarantine(self, owner):
        check(owner == self.owner)
        self.blocked = True

    def drain(self, owner):
        check(owner == self.owner and self.remapped and not self.read(4) & 7)
        self.remapped = False
        return owner


def response(packet, seq):
    raw = bytearray(packet)
    pack_into("<II", raw, 32, 0, seq)
    pack_into("<II", raw, 64, 0, 0)
    pack_into("<I", raw, 32, reduce(xor, unpack("<1024I", raw)))
    return bytes(raw)


class Board:
    def __init__(self, domain, pasid, epoch, *, consume_tile=None):
        self.owner = (domain, pasid, epoch)
        self.pcie = Port(self.owner)
        self.window = Window(*self.owner, 0x1000000, 128 << 20)
        self.consume_tile = consume_tile
        self.vram = bytearray(1 << 20)
        self.tail = self.stamp = self.cid = self.bound = 0
        self.live = None
        self.stopped = self.done = False
        self.channel = Channel(self, self.window, OBJECTS, ARENA, FRAME)

    def bootstrap(self, plan, bar):
        check(self.pcie.remapped and self.pcie.read(4) & 7 == 6 and plan.window == self.window)
        check(bar.wc_address(OBJECTS[8], 65536) == BASE+OBJECTS[8])
        check(bar.wc_address(OBJECTS[9], PAGE) == BASE+OBJECTS[9])
        check(plan.address+len(plan.tables) == self.window.base+self.window.size)
        # Verify the radix-3 walk for the GSP, including a partial final table.
        pages = len(plan.parts[0].pages)//PAGE
        for n in range(pages):
            a = unpack_from("<Q", plan.tables, 0)[0]
            b = unpack_from("<Q", plan.tables, a-plan.address+8*(n//512))[0]
            c = unpack_from("<Q", plan.tables, b-plan.address+8*(n % 512))[0]
            check(c == plan.parts[0].iova+n*PAGE)
        raw = bytearray(PAGE)
        pack_into("<6I", raw, 40, 1, 0, 0x3000000, 0x43505256, 32, 0x1001)
        return (*self.owner, WPR, 24 << 30, 1, 51), response(raw, 51)

    def exchange(self, i, packet):
        check(not self.stopped and self.bound == i and 0 <= i < 3)
        expect = bytearray(PAGE)
        check(engine().call("request", words(*OBJECTS), CLASSES[i], i, expect) and expect == packet)
        self.bound += 1
        return response(packet, 52+i)

    def userd(self):
        check(not self.stopped and self.bound == 3 and self.live is None)
        return bytes(self.vram[OBJECTS[9]:OBJECTS[9]+512])

    def post(self, loan, push, first, entries, tail):
        check(self.live is None and self.bound == 3 and not self.stopped)
        check(self.pcie.remapped and self.pcie.read(4) & 7 == 6)
        check(loan.owner == self.owner and loan.iova == FRAME and loan.cid > self.cid
              and loan.stamp == self.stamp+1 and len(loan.data) == PAGE
              and first == self.tail and tail == (first+2) % 512)
        # Reconstruct both descriptors from the board allocation. Nothing
        # in the incoming tile selects a DMA address, object or QMD.
        length = unpack_from("<I", push, 28)[0]
        expected, fifo = bytearray(256), bytearray(16)
        check(engine().call("program", words(*OBJECTS), ARENA, length,
                            loan.stamp, expected, fifo) == 2)
        check(push == expected and entries == fifo and not any(loan.data[length:]))
        self.live = loan
        self.stamp, self.cid, self.tail = loan.stamp, loan.cid, tail
        start = OBJECTS[7]+first*8
        self.vram[start:start+16] = entries
        self.vram[0x30000:0x30100] = push
        self.vram[0x32000:0x33000] = loan.data
        pack_into("<I", self.vram, 0x34000, self.stamp)
        if self.consume_tile is not None:
            self.consume_tile(bytes(self.vram[0x32000:0x33000]))
        pack_into("<I", self.vram, 0x34004, self.stamp)
        pack_into("<II", self.vram, OBJECTS[9]+136, tail, tail)
        self.done = True

    def completion(self):
        check(self.live and self.done and not self.stopped)
        i = OBJECTS[9]+136
        return bytes(self.vram[i:i+8]+self.vram[0x34000:0x34008])

    def reset(self, key):
        check(key[:4] == (*self.owner, FRAME))
        self.stopped = True
        return key

    def invalidate(self, key):
        check(key[:4] == (*self.owner, FRAME))
        if self.stopped:
            check(not self.pcie.remapped and not self.pcie.read(4) & 7)
            self.vram[:] = bytes(len(self.vram))
        else:
            check(self.live and self.done and key[4:] == (self.cid, self.stamp))
            self.vram[0x32000:0x33000] = bytes(PAGE)
        self.live = None
        self.done = False
        return key
