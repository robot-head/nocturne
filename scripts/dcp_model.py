"""Independent disp0 peer for hosted VesperGlass. All device events are scripted."""
from collections import deque
from dataclasses import replace
from itertools import count
from struct import pack

import dart
from apple_agx_dcp import Dcp, Panel, PAGE
from astral_cli import subdirectory
from astral_firmware import Bundle
from astral_store import Store
from rtkit import WAKE


def check(value):
    if not value:
        raise OSError("unexpected AFK transaction")


def panel(width, height, *, hz=120, epoch=1):
    stride = (width*4 + 63) & -64
    size = (stride*height + PAGE-1) & -PAGE
    return Panel(epoch, 2, hz, width, height, stride, 0x400000,
                 0x800000, 0x804000, 0x808000, 0x80c000,
                 tuple(0x1000000 + i*size for i in range(3)))


def header(reader, writer):
    return pack("<I60xI60xI60x", 4096, reader, writer)


def message(p, seq, size, reply=0):
    return (pack("<4sIII", b"IOP ", 70, p.channel, 4 if reply else 3)
            + pack("<BH13x", 2, seq)
            + pack("<IBBH16x", 30, 4, 0x20 if reply else 0x30, 0xc0)
            + pack("<IQQII44x", 0, p.rx, p.tx, reply or PAGE, size))


def layer(p, addr):
    plane = pack("<IQII4III", 0, addr, 0, p.stride, 0, 0, 0, 0, 1, 0)
    image = plane + bytes(88) + pack("<7IB3x", 0, 1, p.width, p.height, 1, 2, 1, 0)
    rect = pack("<4I", p.width, p.height, 0, 0)
    return bytes(8) + image + bytes(8) + rect*2 + bytes(4)


class Board:
    """A dedicated AFK service. The virtual clock advances only at latch."""
    def __init__(self, grant):
        self.panel = grant
        self.incoming = deque()
        self.seq = self.rx = self.tx = self.serial = self.front = self.swap = 0
        self.slots = {}
        self.space = None
        self.pages = {}
        self.reply = self.next = self.owner = None
        self.stopped = False

    def receive(self):
        return self.incoming.popleft() if self.incoming else None

    def send(self, low, high):
        if high == 0:
            if low == WAKE:
                check(not self.incoming and self.owner is None)
                self.incoming.extend([(0x100000000c000b, 0), (0x80000000000001, 0),
                                      (0x88000100000009, 0), (0x70000000000020, 0),
                                      (0xb0000000000020, 0)])
            return
        check(high == 35 and self.reply and low == 0xa2000000000000 | self.tx)
        self.incoming.append((0x85000000000000, 35))

    def channel(self):
        return b"disp0-service", self.panel.channel, self.queues()

    def queues(self):
        return header(self.tx, self.tx) + header(self.rx, (self.rx+128) % 4096 if self.reply else self.rx)

    def install(self, grant, owner):
        check(self.panel == grant and self.owner is None)
        self.owner = owner
        stream, epoch, plane = owner
        # Three 4096 x 4096 BGRA surfaces and the four control pages fit
        # below 256 MiB, including a guard before the first frame.
        size = (grant.stride*grant.height + PAGE-1) & -PAGE
        self.space = dart.Space((plane, epoch, stream),
                                size=max(grant.frames)+size-0x400000)
        for addr, mode in ((grant.tx, dart.READ), (grant.rx, dart.WRITE),
                           (grant.commands, dart.BOTH), (grant.responses, dart.BOTH)):
            self.pages[addr] = self.space.map(addr, PAGE, mode)
        return owner

    def map(self, frame):
        p = self.panel
        size = p.stride*p.height
        check(not self.stopped and not self.next and frame.serial == self.serial+1
              and frame.iova == p.frames[self.serial % 3] and frame.iova not in self.slots
              and frame.epoch == self.owner[1] and frame.plane == self.owner[2]
              and len(frame.pixels) == (size+PAGE-1) & -PAGE and not any(frame.pixels[size:]))
        self.slots[frame.iova] = self.next = frame
        self.pages[frame.iova] = self.space.map(frame.iova, len(frame.pixels), dart.READ)

    def _scan(self, addr):
        p = self.panel
        self.space.access(self.pages[addr], addr, p.stride*p.height, dart.READ)

    def publish(self, flip):
        p = self.panel
        check(self.next and not self.reply and flip.slot == self.tx)
        command = (15, 16, 18)[self.seq % 3]
        data = b"" if command == 15 else bytes(12) if command == 18 else layer(p, self.next.iova)
        size = 16+len(data)
        self.space.access(self.pages[p.commands], p.commands+192+self.tx, 128, dart.READ)
        self.space.access(self.pages[p.tx], p.tx, size, dart.READ)
        check(flip.payload == pack("<II8x", command, size)+data)
        check(flip.message == message(p, self.seq+1, size))
        self.seq += 1
        self.tx = (self.tx+128) % 4096
        if command == 15:
            self.swap += 1
        count = 28 if command == 15 else 8
        self.space.access(self.pages[p.rx], p.rx, count, dart.WRITE)
        self.space.access(self.pages[p.responses], p.responses+192+self.rx, 128, dart.WRITE)
        self.space.access(self.pages[p.commands], p.commands+64, 4, dart.WRITE)
        self.space.access(self.pages[p.responses], p.responses+128, 4, dart.WRITE)
        response = pack("<II12xI4x", command, count, self.swap if command == 15 else 0)
        self.reply = message(p, self.seq, size, count)+response

    def sample(self):
        check(self.reply)
        return self.queues()+self.reply

    def consume(self, head):
        check(self.reply and head == (self.rx+128) % 4096)
        self.rx, self.reply = head, None

    def latch(self, key):
        check(not self.reply and self.next and self.seq == self.next.serial*3
              and key[:-1] == (*self.owner, self.next.serial, self.next.iova, self.swap))
        self._scan(self.next.iova)
        self.front, self.serial = self.next.iova, self.next.serial
        self.next = None
        return key

    def image(self):
        """Read the latched BGRA surface with its display stride."""
        p = self.panel
        check(self.front and self.front in self.slots and not self.stopped)
        self._scan(self.front)
        src = self.slots[self.front].pixels
        width = p.width*4
        out = bytearray(width*p.height)
        for y in range(p.height):
            line = src[p.stride*y:p.stride*y+width]
            for i, chan in enumerate((2, 1, 0, 3)):
                out[y*width+i:(y+1)*width:4] = line[chan::4]
        return bytes(out)

    def reset(self, stream, epoch, base):
        self.stopped = True
        self.incoming.clear()
        return epoch, stream, base

    def invalidate(self, stream, epoch, base, size):
        check(self.stopped and base == self.panel.scratch and size == 3 << 20
              and (self.owner is None or self.owner[:2] == (stream, epoch)))
        return epoch, stream, base

    def _release(self, addr):
        if addr in self.pages:
            self.space.drain(self.pages[addr])
            del self.pages[addr]

    def drain(self, key, reset):
        addr = key[4]
        check(self.stopped == reset and key[:3] == self.owner)
        check(addr in self.panel.frames or reset and addr == self.panel.tx)
        if not reset:
            check(addr != self.front and self.slots[addr].serial == key[3])
        self._release(addr)
        self.slots.pop(addr, None)
        if reset and addr == self.panel.tx:
            for ctrl in (self.panel.rx, self.panel.commands, self.panel.responses):
                self._release(ctrl)
            if self.space is not None:
                self.space.close()
            self.next = self.reply = None
        return key


class ModeledPlane:
    """Adapt a VesperGlass presentation to a t8132 display service."""
    def __init__(self, width, height, identity, epochs):
        self.width, self.height = width, height
        self._identity, self._epochs = identity, epochs
        self._tick = 0
        self._open()

    def _open(self):
        store, root, handoff = self._identity
        grant = panel(self.width, self.height, epoch=next(self._epochs))
        self.board = Board(grant)
        self.driver = Dcp(self.board, grant)
        with Store(store) as packages, subdirectory(handoff) as directory:
            self.driver.start(Bundle(packages, root, "t8132"), directory)

    def present(self, paint, scanout, *, tick):
        if type(tick) is not int or tick <= self._tick:
            raise ValueError("non-increasing display tick")
        if self.driver.serial >= 65535//3:
            self.close()
            self._open()
        due = tick*1_000_000_000//self.driver.panel.hz
        latch = self.driver.present(paint, due=due)
        with memoryview(self.board.image()) as visible:
            scanout(visible)
        self._tick = tick
        return replace(latch.ticket, tick=tick)

    def close(self):
        if not self.driver.close():
            raise OSError("DCP failed to drain")


def factory(store, root, handoff):
    epochs = count(1)
    return lambda w, h: ModeledPlane(w, h, (store, root, handoff), epochs)
