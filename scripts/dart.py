"""Scripted T8110 DART register interface for the t8132 device peers.

Each Space models a single-writer stream with an exclusive table and
buffer grant. The Vesper driver builds and walks the actual 16 KiB pages.
This peer models a coherent device. Barriers record required ordering
without accessing physical registers or changing CPU cache state.
"""
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from struct import pack, unpack, unpack_from

import local_library

PAGE = 0x4000
INSTALL, ONLINE, PUBLISH, DRAIN, STOP, RETIRED, WAIT, POISON, MAPPED, RELEASED = range(1, 11)
BUSY = 1 << 31
READ, WRITE, BOTH = 1, 2, 3


@lru_cache(maxsize=1)
def engine():
    return local_library.load("drivers/dart", "dart", {
        "leaf": ("u64", "u64"),
        "footprint": ("u64", "u64", "u64"),
        "attach": ("word_buffer", "words", "words", "buffer"),
        "registers": ("words", "word_buffer"),
        "update": ("word_buffer", "words", "buffer"),
        "observe": ("word_buffer", "words", "buffer"),
        "translate": ("words", "bytes", "u64", "u64"),
        "resolve": ("words", "bytes", "words"),
    })


def words(*values):
    if any(type(v) is not int or not 0 <= v < 1 << 64 for v in values):
        raise ValueError("DART word out of range")
    return pack(f"<{len(values)}Q", *values)


@dataclass(frozen=True)
class Lease:
    owner: tuple
    serial: int
    base: int
    size: int
    mode: int


class Bank:
    """A register bank with write-one stream controls and a delayed flush."""
    def __init__(self, *, va_bits=36, pa_bits=42, count=256):
        self.regs = {0: 14 << 24, 8: pa_bits << 24 | va_bits << 16, 12: count}
        self.trace = deque(maxlen=256)
        self.enabled = set()
        self.reserved = {}
        self.epochs = {}
        self.delay = 1
        self.busy = 0

    def read32(self, addr):
        if addr == 0x80 and self.busy:
            self.busy -= 1
            return BUSY
        return self.regs.get(addr, 0)

    def write32(self, addr, value):
        self.trace.append((addr, value))
        if 0xc00 <= addr < 0xc40:
            for k in range(32):
                if value & (1 << k):
                    sid = ((addr & 31) >> 2)*32+k
                    (self.enabled.add if addr < 0xc20 else self.enabled.discard)(sid)
        elif addr == 0x80:
            if self.busy or value >> 8 != 1:
                raise OSError("invalid DART flush")
            self.busy = self.delay
        else:
            self.regs[addr] = value

    def barrier(self):
        self.trace.append("dmb")


class Space:
    def __init__(self, owner, *, bank=None, table=0x800000000,
                 pool=0x810000000, start=0x400000, size=0x7c00000):
        self.bank = bank or Bank()
        self.owner = tuple(owner)
        self.state = bytearray(80*8)
        self.leases = {}
        self.failed = False
        self.driver = engine()
        _, epoch, sid = self.owner
        grant = words(*self.owner, table, pool, start, size)
        if (sid >= 256 or sid in self.bank.enabled or sid in self.bank.reserved
                or epoch <= self.bank.epochs.get(sid, 0)):
            raise ValueError("unavailable DART stream")
        regs = [self.bank.read32(a) for a in (
            0, 8, 12, 0x200, 0x1000+4*sid, 0x1400+4*sid, 0x100, 0x80)]
        self.ram = bytearray(self.driver.call("footprint", regs[1] >> 16 & 63, start, size))
        if self.driver.call("attach", self.state, grant, words(*regs), self.ram) != INSTALL:
            raise ValueError("invalid DART stream grant or configuration")
        intervals = ((table, table+len(self.ram)), (pool, pool+size))
        if any(a < d and c < b for grant in self.bank.reserved.values()
               for a, b in intervals for c, d in grant):
            raise ValueError("DART physical grant already reserved")
        self.bank.reserved[sid] = intervals
        self.bank.epochs[sid] = epoch
        self._flush(INSTALL, ONLINE)

    @property
    def phase(self):
        return unpack_from("<Q", self.state)[0]

    def _sample(self, serial):
        bank = self.bank
        sid = self.owner[2]
        sample = words(*self.owner, serial, *(bank.read32(a) for a in (
            0x80, 0x1400+4*sid, 0x1000+4*sid, 0x100, 0x170, 0x174)))
        return self.driver.call("observe", self.state, sample, self.ram)

    def _disable(self):
        self.failed = True
        sid = self.owner[2]
        self.bank.write32(0xc20+4*(sid//32), 1 << (sid % 32))
        self.bank.barrier()

    def _flush(self, op, expected):
        plan = bytearray(10*8)
        serial = self.driver.call("registers", bytes(self.state), plan)
        if not serial:
            raise OSError("missing DART register plan")
        reg = unpack("<10Q", plan)
        bank = self.bank
        try:
            if op in (INSTALL, STOP):
                bank.write32(*reg[:2])
                bank.barrier()
                bank.write32(*reg[2:4])
                bank.write32(*reg[4:6])
            bank.barrier()
            bank.write32(*reg[6:8])
            while True:
                result = self._sample(serial)
                if result != WAIT:
                    break
            if result != expected:
                raise OSError("DART configuration, translation or flush failed")
            bank.barrier()
            if op == INSTALL:
                bank.write32(*reg[8:])
                bank.barrier()
            return serial
        except Exception:
            self._disable()
            raise

    def _change(self, op, expected, token=0, base=0, size=0, mode=0):
        if self.failed:
            raise OSError("DART stream quarantined")
        q = words(*self.owner, op, token, base, size, mode)
        if self.driver.call("update", self.state, q, self.ram) != op:
            if self.phase == POISON:
                self._disable()
            raise OSError("rejected DART mapping change")
        return self._flush(op, expected)

    def map(self, base, size, mode):
        serial = self._change(PUBLISH, MAPPED, 0, base, size, mode)
        lease = Lease(self.owner, serial, base, size, mode)
        self.leases[serial] = lease
        return lease

    def access(self, lease, addr, length, mode):
        if self.failed or self.leases.get(lease.serial) is not lease or self.owner[2] not in self.bank.enabled:
            raise OSError("stale DART receipt or disabled stream")
        seq = unpack_from("<Q", self.state, 10*8)[0]
        if self._sample(seq) != ONLINE:
            self._disable()
            raise OSError("DART stream fault")
        q = words(*lease.owner, lease.serial, addr, length, mode)
        pa = self.driver.call("resolve", bytes(self.state), memoryview(self.ram).toreadonly(), q)
        if not pa:
            raise OSError("DART transfer outside lease")
        return pa

    def drain(self, lease):
        if self.leases.get(lease.serial) is not lease:
            raise OSError("stale DART receipt")
        self._change(DRAIN, RELEASED, lease.serial, lease.base, lease.size, lease.mode)
        del self.leases[lease.serial]

    def close(self):
        if self.phase != RETIRED:
            self._change(STOP, RETIRED)
            del self.bank.reserved[self.owner[2]]
