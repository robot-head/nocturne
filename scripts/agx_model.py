"""A single AGX work queue backed by scripted ASC, UAT and DART interfaces.

This peer consumes RunCmdQueue entries and produces flag and stamp records.
The optional consumer receives only the read-only granted tile bytes. No
vendor firmware or physical compute pipeline is executed here.
"""
from collections import deque
from struct import pack, pack_into

from apple_agx_dcp import PAGE
from rtkit import REGION, WAKE
from uat import Context, Region


def check(value):
    if not value:
        raise OSError("inconsistent AGX queue or address grant")


class Board:
    def __init__(self, *, region=None, consume_tile=None):
        self.region = region or Region()
        self.consume_tile = consume_tile
        self.head = self.read = self.tail = self.write_ptr = self.serial = 0
        self.incoming = deque()
        self.owner = self.context = self.grant = None
        self.work = None
        self.packets = {}
        self.stopped = self.awaiting = False

    def receive(self):
        return self.incoming.popleft() if self.incoming else None

    def send(self, low, high):
        if high == 0:
            if low == WAKE:
                check(not self.incoming and self.owner is None)
                # Versions 11..15, management and app endpoints 32/33.
                self.incoming.extend([(0x100000000f000b, 0), (0x80000000000001, 0),
                                      (0x88000100000003, 0), (0x70000000000020, 0),
                                      (0xb0000000000020, 0)])
            return
        check(high == 33 and self.work and self.awaiting and not self.stopped)
        check(low == (0x83000000000002 | self.grant.lane << 2))
        self._kick()

    def install(self, grant, owner):
        check(self.owner is None and owner[1:] == (grant.epoch, grant.context, grant.pages[9]))
        self.grant = grant
        self.owner = owner
        self.context = Context(self.region, owner[0], grant)
        self.buffers = [bytearray(PAGE) for _ in range(9)]
        return owner

    def queues(self):
        # CommandQueuePointers and channel head/tail snapshots.
        raw = bytearray(192)
        pack_into("<I44xI12xI12xI", raw, 0, self.head, self.head, self.head, 0x500)
        pack_into("<I28xI", raw, 96, self.tail, self.tail)
        pack_into("<I28xI", raw, 144, self.read, self.write_ptr)
        return bytes(raw)

    def write(self, work):
        check(not self.stopped and self.work is None and not self.packets and self.read == self.write_ptr)
        check((work.slot, work.tx, work.encoder) == (self.head, self.tail, self.grant.pages[3]))
        head, tail = (self.head+1) % 0x500, (self.tail+1) % 256
        check(work.command == pack("<IQIIIQ16x", 2, self.grant.pages[0], head,
                                   self.grant.event, int(self.serial == 0), 0))
        check(work.tail == tail and work.stamp == (self.serial+1)*256 and len(work.data) == PAGE)
        self.context.lend()
        self.work = work
        self.awaiting = True
        pack_into("<Q", self.buffers[2], 8*work.slot, work.encoder)
        off = 48*work.tx
        self.buffers[5][off:off+48] = work.command
        self.head, self.tail = head, tail
        self.serial += 1

    def _kick(self):
        work, ctx = self.work, self.context
        ctx.resolve(5, 48*work.tx, 48)
        check(self.buffers[5][48*work.tx:48*(work.tx+1)] == work.command)
        ctx.resolve(0, 0, 8)
        ctx.resolve(2, 8*work.slot, 8)
        check(self.buffers[2][8*work.slot:8*(work.slot+1)] == pack("<Q", work.encoder))
        ctx.resolve(3, 0, PAGE)
        ctx.resolve(9, 0, PAGE)
        if self.consume_tile is not None:
            self.consume_tile(work.data)
        ctx.resolve(1, 0, 4, True)
        ctx.resolve(4, 0, 4, True)
        pack_into("<I", self.buffers[1], 0, self.head)
        pack_into("<I", self.buffers[4], 0, self.tail)
        self.awaiting = False
        self._flag(work.stamp)

    def _flag(self, stamp, notify=0x42000000000000):
        check(len(self.packets) < 255)
        slot = (self.write_ptr+len(self.packets)) % 256
        self.context.resolve(7, slot*56, 56, True)
        self.context.resolve(8, 0, 8, True)
        self.context.resolve(6, 32, 4, True)
        flags = 1 << self.grant.event
        msg = pack("<I", 1)+flags.to_bytes(16, "little")+bytes(36)
        self.buffers[7][slot*56:slot*56+56] = msg
        self.packets[slot] = stamp
        self.incoming.append((notify, 32))

    def sample(self, slot):
        check(not self.stopped and slot == self.read == self.write_ptr and slot in self.packets)
        self.write_ptr = (slot+1) % 256
        pack_into("<II", self.buffers[8], 0, self.packets[slot], 0)
        pack_into("<I", self.buffers[6], 32, self.write_ptr)
        event = bytes(self.buffers[7][slot*56:slot*56+56])
        return event + bytes(self.buffers[8][:8]) + self.queues()

    def consume(self, head):
        check(not self.stopped and head == self.write_ptr and self.read in self.packets)
        del self.packets[self.read]
        self.read = head
        pack_into("<I", self.buffers[6], 0, head)

    def reset(self, stream, epoch, base):
        check(self.owner is None or (self.owner[:2] == (stream, epoch)
                                     and self.grant.scratch == base))
        self.stopped = True
        self.incoming.clear()
        return epoch, stream, base

    def invalidate(self, stream, epoch, base, size):
        check(self.stopped and size == REGION and (self.owner is None or
              (self.owner[:2] == (stream, epoch) and self.grant.scratch == base)))
        return epoch, stream, base

    def drain(self, key, reset):
        check(reset == self.stopped and key[:4] == self.owner)
        if reset:
            if self.context is not None:
                self.context.retire(self.owner)
            self.packets.clear()
        else:
            check(not self.awaiting and not self.packets and self.work and key[5] == self.work.stamp)
            check(self.buffers[8][:8] == pack("<II", key[5], 0))
            self.context.reclaim()
        self.work = None
        return key
