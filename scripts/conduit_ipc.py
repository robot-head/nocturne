"""Linux Conduit descriptor transport. One producer and one in-order consumer."""
from array import array
from contextlib import contextmanager
import fcntl
import os
import socket
import struct

from conduit import DataLane, GET_SEALS, HEADER, MAX_BYTES, PageWriter, SCHEMA, SEALS, TABLE, Table


PREFIX = struct.Struct("<4sQ")
PAGE = b"NCP1"
ACK = b"NCA1"
END = b"NCE1"
LIMIT = (1 << 64)-1
ANCILLARY = socket.CMSG_SPACE(array("i").itemsize)


def pair():
    return socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)


def require(ok):
    if not ok:
        raise ValueError("invalid Conduit transport message")


def send_packet(sock, data, fd=None):
    rights = [] if fd is None else [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array("i", [fd]))]
    if sock.sendmsg([data], rights, socket.MSG_NOSIGNAL) != len(data):
        raise BrokenPipeError("short Conduit packet")


@contextmanager
def packet(sock, limit):
    # CMSG_SPACE includes alignment padding. A nominal one-fd buffer may
    # receive two descriptors. Collect and close every delivered fd, including
    # on truncation, malformed envelopes and exceptions raised by the caller.
    data, ancillary, flags, _ = sock.recvmsg(limit, ANCILLARY, socket.MSG_CMSG_CLOEXEC)
    handles = array("i")
    try:
        valid = True
        for level, kind, raw in ancillary:
            if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
                n = len(raw) // handles.itemsize * handles.itemsize
                handles.frombytes(raw[:n])
                valid &= n == len(raw)
            else:
                valid = False
        require(valid and not flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC))
        if not data:
            raise BrokenPipeError("Conduit peer exited before completion")
        yield data, handles
    finally:
        for handle in handles:
            os.close(handle)


class Endpoint:
    def __init__(self, sock):
        require(sock.family == socket.AF_UNIX and sock.type == socket.SOCK_SEQPACKET)
        self.sock = sock
        self.finished = False

    def close(self):
        self.sock.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class Sender(Endpoint, PageWriter):
    """Return from offer after handing the kernel a reference to the sealed page."""
    def __init__(self, sock, capacity=16):
        super().__init__(sock)
        require(type(capacity) is int and 1 <= capacity <= 256)
        self.capacity = capacity
        self.issued = self.retired = 0

    def _ack(self):
        try:
            with packet(self.sock, PREFIX.size) as (raw, handles):
                require(not handles and raw == PREFIX.pack(ACK, self.retired+1))
            self.retired += 1
        except BlockingIOError:
            raise
        except BaseException:
            self.close()
            raise

    def offer(self, header, fd, expected):
        require(not self.finished and self.issued < LIMIT and type(header) is bytes
                and len(header) == HEADER.size and HEADER.unpack(header)[2] == expected)
        require(fcntl.fcntl(fd, GET_SEALS) & SEALS == SEALS and os.fstat(fd).st_size <= MAX_BYTES)
        if self.issued-self.retired == self.capacity:
            self._ack()
        number = self.issued+1
        send_packet(self.sock, PREFIX.pack(PAGE, number)+header, fd)
        self.issued = number
        return number

    def finish(self):
        require(not self.finished)
        while self.issued != self.retired:
            self._ack()
        send_packet(self.sock, PREFIX.pack(END, self.retired))
        self.finished = True


class Receiver(Endpoint):
    """Validate the receiving role's own schema before making a mapping visible."""
    def __init__(self, sock, *, kinds=tuple(SCHEMA), layout=None):
        super().__init__(sock)
        self.schemas = {kind: SCHEMA[kind] for kind in kinds}
        if layout is not None:
            require(not layout.text)
            self.schemas[TABLE] = layout.schema
            self.columns = tuple(layout.ids)
        self.lane = DataLane(1)
        self.consumed = 0
        self.busy = False

    def _accept(self):
        with packet(self.sock, PREFIX.size+HEADER.size) as (data, handles):
            require(len(data) >= PREFIX.size)
            op, sequence = PREFIX.unpack_from(data)
            if op == END:
                require(len(data) == PREFIX.size and not handles and sequence == self.consumed)
                return False
            require(op == PAGE and sequence == self.consumed+1 and len(handles) == 1
                    and len(data) == PREFIX.size+HEADER.size)
            header = data[PREFIX.size:]
            kind = HEADER.unpack(header)[1]
            require(kind in self.schemas)
            # DataLane duplicates the handle and rechecks seals, length and
            # wire invariants in Vesper. The received reference dies here.
            require(self.lane.offer(header, handles[0], self.schemas[kind]) == sequence)
            return True

    @contextmanager
    def receive(self):
        """Yield None only after an explicit end matching the last returned credit."""
        require(not self.busy and not self.finished)
        self.busy = True
        try:
            try:
                more = self._accept()
            except BlockingIOError:
                raise
            except BaseException:
                self.close()
                raise
            if not more:
                self.finished = True
                yield None
                return
            try:
                with self.lane.receive() as frame:
                    if frame.descriptor.kind == TABLE:
                        Table(frame, self.columns)
                    yield frame
                self.consumed += 1
                send_packet(self.sock, PREFIX.pack(ACK, self.consumed))
            except BaseException:
                # A failed renderer must never acknowledge a partial display.
                self.close()
                raise
        finally:
            self.busy = False

    def close(self):
        self.sock.close()
        self.lane.close()
