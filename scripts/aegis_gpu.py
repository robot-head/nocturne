"""One GPU channel per Aegis guest, with fixed kernels and a scripted board."""
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import select
import struct
import subprocess
from time import monotonic

from astral_cli import subdirectory
from astral_firmware import Bundle
from astral_manifest import check
from gpu_grant import AD102, AGX, Grant
from rv64 import ROOT


class Compute:
    """A fresh Vulkan worker. Never share its buffers with another channel."""
    def __init__(self):
        path = Path(os.environ.get("NOCTURNE_VELLO", ROOT/"build/vello/debug/nocturne-vello"))
        if not path.is_file():
            raise ValueError("build the compute port with sh scripts/build-vello.sh")
        self.proc = subprocess.Popen([path, "--tile"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     bufsize=0)
        self.write = self.proc.stdin.fileno()
        self.read = self.proc.stdout.fileno()
        os.set_blocking(self.write, False)
        os.set_blocking(self.read, False)

    def dispatch(self, packet, count):
        deadline = monotonic()+15
        view = memoryview(packet)
        while view:
            if not select.select([], [self.write], [], max(0, deadline-monotonic()))[1]:
                raise TimeoutError("compute request timed out")
            n = os.write(self.write, view)
            check(n > 0, "compute worker closed")
            view = view[n:]
        result = bytearray()
        while len(result) < count:
            if not select.select([self.read], [], [], max(0, deadline-monotonic()))[0]:
                raise TimeoutError("compute response timed out")
            data = os.read(self.read, count-len(result))
            check(data, "short compute response")
            result.extend(data)
        return bytes(result)

    def close(self):
        self.proc.stdin.close()
        self.proc.stdout.close()
        try:
            check(self.proc.wait(timeout=3) == 0, "compute worker failed")
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
            raise


class Stream:
    """One in-flight request. Only a fenced result can leave the adapter."""
    def __init__(self, grant, compute):
        self.grant, self.compute = grant, compute
        self.channel = None
        self.input = bytearray()
        self.output = None
        self.output_size = 0
        self.closed = False

    def consume(self, tile):
        payload = self.input[16:]
        check(self.output is None and self.output_size and len(payload) <= len(tile)
              and tile[:len(payload)] == payload and not any(tile[len(payload):]),
              "unexpected GPU tile")
        self.output = self.compute.dispatch(self.input[:16]+tile[:len(payload)], self.output_size)

    def feed(self, data):
        check(not self.closed and data and len(self.input)+len(data) <= 16400,
              "unexpected GPU stream data")
        self.input.extend(data)
        if len(self.input) < 16:
            return
        size, self.output_size = self.grant.shape(bytes(self.input[:16]))
        check(len(self.input) <= size+16, "overlapping GPU commands")
        if len(self.input) < size+16:
            return
        packet = bytes(self.input)
        serial = self.grant.begin(packet)
        tile = packet[16:]+bytes(-size % 16)
        stamp = self.channel.submit(tile, serial)
        check(self.output is not None, "missing compute result")
        self.grant.complete(stamp, len(self.output))
        result = struct.pack("<4sIII", b"NGR1", serial, stamp, len(self.output))+self.output
        self.input.clear()
        self.output = None
        self.output_size = 0
        return result

    def finish(self, status):
        check(status or not self.input, "incomplete GPU command")
        self.closed = True


@contextmanager
def connect(image, firmware, handoff=None):
    # A separate, signed firmware package is always pinned. No contents
    # from the guest root are used as device initialization records.
    check(image.tier == 2 and image.gpu in (AD102, AGX), "missing signed GPU request")
    epoch = secrets.randbits(63)+1
    if image.gpu == AD102:
        import nv_model
        check(handoff is None, "unexpected Apple handoff")
        bundle = Bundle(image.store, firmware, "ad102")
        grant = Grant(image, nv_model.GROUP, 5, 9, epoch)
    else:
        import agx_model
        from apple_agx_dcp import Agx, Grant as Pages, PAGE
        check(handoff is not None, "missing Apple handoff")
        bundle = Bundle(image.store, firmware, "t8132")
        pages = Pages(epoch, 2, 1, 94, 0x400000, tuple(0x100000+i*PAGE for i in range(10)))
        with subdirectory(handoff) as folder:
            device, = (row for row in bundle.attest(folder) if row["role"] == "agx")
        sid = device["stream"]
        grant = Grant(image, pages.context, pages.context, sid, epoch)
    compute = Compute()
    try:
        stream = Stream(grant, compute)
        if image.gpu == AD102:
            board = nv_model.Board(5, 9, epoch, consume_tile=stream.consume)
            stream.channel = board.channel
            stream.channel.start(bundle)
        else:
            board = agx_model.Board(consume_tile=stream.consume)
            stream.channel = Agx(board, pages)
            with subdirectory(handoff) as folder:
                stream.channel.start(bundle, folder)
        try:
            if image.gpu == AGX:
                check(stream.channel.mailbox.stream == sid, "Apple stream changed")
            yield stream
        finally:
            stream.closed = True
            check(stream.channel.close(), "GPU reset or drain failed")
            grant.retire()
    finally:
        compute.close()
