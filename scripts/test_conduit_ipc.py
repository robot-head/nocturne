"""Cross-process sealed page delivery and ordered slot retirement."""
from array import array
from contextlib import contextmanager
import fcntl
import multiprocessing
import os
import socket
import struct
import unittest

import conduit as c
from conduit_ipc import ACK, END, PAGE, PREFIX, Receiver, Sender, packet, pair, send_packet
from prism_columns import Batch, Layout

LAYOUT = Layout(("id", "bytes"))


@contextmanager
def page(data=b"test", *, sealed=True):
    handle = os.memfd_create("worker", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        os.write(handle, data)
        if sealed:
            fcntl.fcntl(handle, c.ADD_SEALS, c.SEALS)
        yield handle
    finally:
        os.close(handle)


def worker(sock, report):
    with report, Sender(sock, 2) as sink:
        def fill(buf):
            buf[:4] = b"live"
            return 0, 4
        sink.produce(c.TEXT, 128, fill)
        raw = c.tiled(LAYOUT.ids, [(4, 1), (3, 2)])
        with page(raw) as handle:
            report.send(os.fstat(handle).st_ino)
            sink.offer(c.Descriptor(c.TABLE, 2, LAYOUT.schema, len(raw)).encode(), handle, LAYOUT.schema)
        sink.post(c.DIAG, struct.pack("<IIQQQ", 42, 4, 10, 7, 0), 1)
        sink.post(c.PATHS, struct.pack("<I4B4I", 1, 0, 200, 200, 255, 2, 3, 4, 5), 1)
        sink.post(c.TEXT, b"")
        sink.finish()


class ProcessLane(unittest.TestCase):
    def endpoints(self, capacity=1, **opts):
        a, b = pair()
        a.settimeout(5)
        b.settimeout(5)
        return self.enterContext(Sender(a, capacity)), self.enterContext(Receiver(b, **opts))

    def test_cross_process(self):
        ctx = multiprocessing.get_context("spawn")
        incoming, outgoing = ctx.Pipe(duplex=False)
        a, b = pair()
        b.settimeout(30)
        process = ctx.Process(target=worker, args=(a, outgoing))
        process.start()
        a.close()
        outgoing.close()
        try:
            with incoming, Receiver(b, layout=LAYOUT) as source:
                with source.receive() as frame:
                    self.assertEqual(frame.data, b"live")
                    self.assertTrue(frame.data.readonly)
                with source.receive() as frame:
                    self.assertEqual(frame.sequence, 2)
                    self.assertTrue(incoming.poll(5))
                    handle = source.lane._ring[0][1]
                    self.assertEqual(incoming.recv(), os.fstat(handle).st_ino)
                    self.assertFalse(os.get_inheritable(handle))
                    retained = self.enterContext(source.lane.retain_table(frame))
                with source.receive() as frame:
                    self.assertEqual(list(frame.diagnostics())[0]["end"], 14)
                with source.receive() as frame:
                    self.assertEqual(list(frame.paths())[0][-2:], (4, 5))
                with source.receive() as frame:
                    self.assertEqual(frame.data, b"")
                with source.receive() as end:
                    self.assertIsNone(end)
                self.assertEqual(source.consumed, 5)
            process.join(30)
            self.assertEqual(process.exitcode, 0)
            self.assertEqual(list(Batch.borrow(LAYOUT, retained).rows()),
                             [dict(id=4, bytes=1), dict(id=3, bytes=2)])
        finally:
            if process.is_alive():
                process.terminate()
                process.join()
            process.close()

    def test_backpressure(self):
        sender, reader = self.endpoints()
        sender.sock.setblocking(False)
        reader.sock.setblocking(False)
        with self.assertRaises(BlockingIOError), reader.receive():
            self.fail("empty read")
        for seq in range(1, 257):
            self.assertEqual(sender.post(c.TEXT, b"a"), seq)
            with reader.receive() as frame:
                self.assertEqual(frame.sequence, seq)
                with self.assertRaises(BlockingIOError):
                    sender.post(c.TEXT, b"b")
                with self.assertRaises(ValueError), reader.receive():
                    self.fail("recursive read")
                self.assertEqual(sender.retired, seq-1)
        sender.finish()
        self.assertEqual(sender.retired, 256)
        with reader.receive() as frame:
            self.assertIsNone(frame)
        with self.assertRaises(ValueError):
            sender.post(c.TEXT, b"x")
        with self.assertRaises(ValueError), reader.receive():
            self.fail("read past end")

    def test_peer_failure(self):
        sender, reader = self.endpoints()
        sender.close()
        with self.assertRaises(BrokenPipeError), reader.receive():
            self.fail("unannounced end")
        sender, reader = self.endpoints()
        sender.post(c.TEXT, b"row")
        with self.assertRaisesRegex(RuntimeError, "failed"), reader.receive():
            raise RuntimeError("failed renderer")
        with self.assertRaises(BrokenPipeError):
            sender.finish()
        self.assertEqual((reader.consumed, sender.retired), (0, 0))

    def test_consumer_schema(self):
        for kind, raw, rows, schema in (
            (c.TABLE, c.tiled((1, 2), [(0, 0)]), 1, LAYOUT.schema),
            (c.TABLE, c.tiled(LAYOUT.ids, [(0, 0)]), 1, 42),
            (c.TEXT, b"\033]52;x\a", 0, c.SCHEMA[c.TEXT]),
            (c.DIAG, b"", 0, c.SCHEMA[c.DIAG]),
            (c.TEXT, b"x", 1, c.SCHEMA[c.TEXT]),
        ):
            sender, reader = self.endpoints(layout=LAYOUT, kinds=(c.TEXT,))
            sender.post(kind, raw, rows, schema=schema)
            with self.subTest(kind=kind, schema=schema), self.assertRaises(ValueError), reader.receive():
                self.fail("invalid page")
            self.assertEqual(reader.consumed, 0)

    def test_forged_envelopes(self):
        body = c.Descriptor(c.TEXT, 0, c.SCHEMA[c.TEXT], 4).encode()
        msg = PREFIX.pack(PAGE, 1)+body
        with page() as fd, page(sealed=False) as mutable:
            for payload, handles in ((msg, [mutable]), (msg, []), (msg, [fd, fd]), (msg, [fd]*12),
                                     (msg+b"x", [fd]), (msg[:-1], [fd]), (b"x", [fd]),
                                     (PREFIX.pack(PAGE, 2)+body, [fd]), (PREFIX.pack(END, 1), []),
                                     (PREFIX.pack(END, 0), [fd]), (PREFIX.pack(ACK, 1), [])):
                sender, reader = self.endpoints()
                rights = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array("i", handles))] if handles else []
                sender.sock.sendmsg([payload], rights)
                with self.assertRaises(ValueError), reader.receive():
                    self.fail("invalid transport")
                self.assertTrue(reader.sock.fileno() < 0)

    def test_credit_and_handle_cleanup(self):
        with page() as fd:
            before = len(os.listdir("/proc/self/fd"))
            for count in (0, 1, 2, 12):
                for _ in range(4):
                    sender, reader = self.endpoints()
                    sender.post(c.TEXT, b"value")
                    raw = PREFIX.pack(ACK, 1 if count else 2)
                    data = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array("i", [fd]*count))] if count else []
                    reader.sock.sendmsg([raw], data)
                    with self.assertRaises(ValueError):
                        sender.finish()
                    self.assertEqual(sender.retired, 0)
                    reader.close()
            self.assertEqual(len(os.listdir("/proc/self/fd")), before)
            sender, reader = self.endpoints()
            send_packet(sender.sock, b"data", fd)
            with packet(reader.sock, 4) as (_, handles):
                self.assertFalse(os.get_inheritable(handles[0]))
            with self.assertRaises(OSError):
                os.fstat(handles[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
