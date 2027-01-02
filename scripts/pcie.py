"""Ordered host-bridge boundary. No access to host PCI configuration or MMIO."""
from functools import lru_cache
from struct import pack, unpack

import local_library

WRITE, ISOLATE, ACTIVE, INVALIDATE, CLOSED, QUARANTINE = range(1, 7)
READBACK, REMAPPED, STOP, FENCED = range(1, 5)


@lru_cache(maxsize=1)
def engine():
    return local_library.load("nucleus/pcie", "pcie", {
        "reserve": ("word_buffer", "words", "bytes", "word_buffer"),
        "advance": ("word_buffer", "words", "bytes", "word_buffer"),
        "map_bar": ("words", "words", "u64", "u64"),
    })


def words(row, size):
    if type(row) is not tuple or len(row) != size or any(type(i) is not int or not 0 <= i < 1 << 64
                                                       for i in row):
        raise ValueError("invalid PCIe grant")
    return pack(f"<{size}Q", *row)


class Aperture:
    """A dedicated function and bridge window. Never retry an indeterminate write."""
    def __init__(self, port, owner):
        self.port = port
        self.state = bytearray(16*8)
        self.action = bytearray(3*8)
        allocation = port.resources()
        self.grant = words(allocation, 6)
        if words(allocation[1:4], 3) != words(owner, 3):
            raise ValueError("wrong VT-d address space")
        self.owner = allocation[:4]
        self.pending = None

    def _snapshot(self):
        cfg = self.port.snapshot(self.owner[0])
        if type(cfg) not in (bytes, bytearray) or len(cfg) != 4096:
            raise OSError("incomplete ECAM readback")
        return bytes(cfg)

    def _ack(self, kind):
        return engine().call("advance", self.state, words((*self.owner, kind), 5),
                             self._snapshot(), self.action)

    def _write(self):
        offset, width, value = unpack("<3Q", self.action)
        self.port.write(self.owner[0], offset, width, value)
        return self._ack(READBACK)

    def _quarantine(self):
        self.pending = QUARANTINE
        self.port.quarantine(self.owner)

    def _matches(self, response):
        try:
            return words(response, 4) == self.grant[:32]
        except ValueError:
            return False

    def start(self):
        if self.pending is not None:
            raise ValueError("PCIe lease is single use")
        result = engine().call("reserve", self.state, self.grant, self._snapshot(), self.action)
        if result != WRITE:
            raise ValueError("AD102 cannot accept this BAR1 window")
        try:
            for _ in range(7):
                if result == WRITE:
                    result = self._write()
                elif result == ISOLATE and self._matches(self.port.remap(self.owner)):
                    result = self._ack(REMAPPED)
                else:
                    raise OSError("PCIe resize or VT-d setup failed")
            if result != ACTIVE:
                raise OSError("PCIe bus master unavailable")
            self.pending = ACTIVE
        except BaseException:
            self._quarantine()
            raise

    def wc_address(self, offset, size):
        """Only ordinary VRAM is available to the user-mode command adapter."""
        if self.pending != ACTIVE:
            raise ValueError("inactive BAR1")
        words((offset, size), 2)
        base = engine().call("map_bar", bytes(self.state), words(self.owner, 4), offset, size)
        if not base:
            raise ValueError("outside the usable BAR1 aperture")
        return base

    def close(self):
        if self.pending == ACTIVE:
            try:
                if self._ack(STOP) != WRITE or self._write() != INVALIDATE:
                    raise OSError("PCIe shutdown could not be confirmed")
                self.pending = INVALIDATE
            except BaseException:
                self._quarantine()
                raise
        if self.pending == INVALIDATE:
            if not self._matches(self.port.drain(self.owner)):
                return False
            try:
                if self._ack(FENCED) != CLOSED:
                    raise OSError("PCIe shutdown readback changed")
                self.pending = CLOSED
            except BaseException:
                self._quarantine()
                raise
        return self.pending == CLOSED
