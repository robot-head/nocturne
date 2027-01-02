"""Shared backing for AGX firmware (DART) and GPU (UAT) on a scripted board.

Both views resolve to the same physical data pages. They are independent
translations. Each context has one narrow TTBR0 mapping and a dedicated
DART SID. TTBR1 remains owned by the coprocessor.
"""
from collections import deque
from functools import lru_cache
from struct import pack_into, unpack_from

import dart
from dart import PAGE, words
import local_library


@lru_cache(maxsize=1)
def engine():
    return local_library.load("drivers/uat", "uat", {
        "descriptor": ("u64", "u64"),
        "root": ("words",),
        "install": ("buffer", "words"),
        "tile": ("buffer", "words", "u64", "u64"),
        "access": ("bytes", "words", "u64", "u64", "u64", "u64"),
        "retire": ("buffer", "words", "words"),
    })


class Region:
    """Scripted 64-entry table of paired roots and a synchronous ASID fence."""
    def __init__(self):
        self.bank = dart.Bank()
        self.roots = bytearray(16*64)
        self.epochs = {}
        self.active = {}
        self.trace = deque(maxlen=128)

    def read(self, ctx):
        return unpack_from("<Q", self.roots, ctx*16)[0]

    def replace(self, ctx, old, new):
        if self.read(ctx) != old:
            raise OSError("unexpected AGX TTBR0")
        pack_into("<Q", self.roots, ctx*16, new)

    def invalidate(self, asid):
        self.trace.append(asid)
        return asid


class Context:
    def __init__(self, region, stream, grant):
        self.region = region
        self.driver = engine()
        self.ctx = grant.context
        self.pages = grant.pages
        self.stream = stream
        self.epoch = grant.epoch
        self.leases = {}
        self.quarantined = self.closed = False
        # Each 64 MiB allotment contains two non-overlapping table areas
        # and a 32 MiB pool. The host has no access to firmware TTBR1.
        base = 0x800000000+self.ctx*0x4000000
        start = min(self.pages)
        pool = base+0x1000000
        physical = tuple(pool+a-start for a in self.pages)
        self.grant = words(stream, self.epoch, self.ctx, base+0x100000, *self.pages, *physical)
        self.ttbr = self.driver.call("root", self.grant)
        if (not self.ttbr or self.ctx in region.active or region.read(self.ctx)
                or self.epoch <= region.epochs.get(self.ctx, 0)
                or len(self.pages) != 10):
            raise ValueError("unavailable AGX context or invalid page grant")
        self.ram = bytearray(3*PAGE)
        self.space = dart.Space((self.ctx, self.epoch, stream), bank=region.bank, table=base,
                                pool=pool, start=start, size=max(self.pages)+PAGE-start)
        region.epochs[self.ctx] = self.epoch
        # Register the context before staging a root. A failed fence must
        # retain its tables until the whole board has been reset.
        region.active[self.ctx] = self
        try:
            for i, addr in enumerate(self.pages[:-1]):
                mode = dart.BOTH if i in (1, 4, 6, 7, 8) else dart.READ
                self.leases[i] = self.space.map(addr, PAGE, mode)
            if self.driver.call("install", self.ram, self.grant) != self.ttbr:
                raise OSError("failed to install UAT tables")
            region.replace(self.ctx, 0, self.ttbr)
            self._sync(self.ctx << 48)
        except BaseException:
            self.quarantined = True
            raise

    def _sync(self, operand):
        try:
            if operand != self.ctx << 48 or self.region.invalidate(operand) != operand:
                raise OSError("failed UAT invalidation")
        except BaseException:
            self.quarantined = True
            raise

    def _online(self):
        if self.closed or self.quarantined or self.region.read(self.ctx) != self.ttbr:
            raise OSError("AGX context unavailable")

    def _tile(self, bind):
        self._sync(self.driver.call("tile", self.ram, self.grant, self.ttbr, int(bind)))

    def lend(self):
        self._online()
        if 9 in self.leases:
            raise OSError("tile already in flight")
        self.leases[9] = self.space.map(self.pages[9], PAGE, dart.READ)
        self._tile(True)

    def resolve(self, index, off, size, write=False):
        self._online()
        if index not in self.leases or not 0 <= off < PAGE:
            raise OSError("unmapped AGX page")
        addr = self.pages[index]+off
        pa = self.space.access(self.leases[index], addr, size, dart.WRITE if write else dart.READ)
        gpu = self.driver.call("access", memoryview(self.ram).toreadonly(), self.grant,
                               self.ttbr, addr, size, int(write))
        if not gpu or gpu != pa:
            raise OSError("inconsistent AGX translation")
        return pa

    def reclaim(self):
        self._online()
        if 9 not in self.leases:
            raise OSError("no outstanding AGX tile")
        self._tile(False)
        self.space.drain(self.leases[9])
        del self.leases[9]

    def retire(self, owner):
        # The reset receipt belongs to the ASC and names the context
        # quiesced by the caller. Drop TTBR0 before returning any tables.
        if self.closed:
            return
        self._online()
        if owner != (self.stream, self.epoch, self.ctx, self.pages[-1]):
            raise OSError("stale AGX reset")
        self.region.replace(self.ctx, self.ttbr, 0)
        operand = self.ctx << 48
        self._sync(operand)
        ack = words(self.stream, self.epoch, self.ttbr, self.region.read(self.ctx), operand)
        if self.driver.call("retire", self.ram, self.grant, ack) != self.ttbr:
            self.quarantined = True
            raise OSError("invalid UAT retirement")
        while self.leases:
            i = next(iter(self.leases))
            self.space.drain(self.leases[i])
            del self.leases[i]
        self.space.close()
        self.closed = True
        del self.region.active[self.ctx]
