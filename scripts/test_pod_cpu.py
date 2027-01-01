from pathlib import Path
from struct import pack, unpack
import subprocess
from tempfile import TemporaryDirectory
import unittest

from atelier_machine import run, rv64
from blake3 import blake3
from chronicle import Cursor, Trace
from pod import Pod
from pod_cpu import ENTRY, TOP, EXIT, MORE, TRAP, Task, advance
from pod_ledger import Rejected
from pod_storage import format_pod
from rv64 import ROOT
from wallet import Right, Wallet

SOURCE = (ROOT/"pod/examples/sum.ves").read_bytes()


def program(*instructions):
    return Task.new(pack("<"+"I"*len(instructions), *instructions), blake3(SOURCE).digest())


class Word(unittest.TestCase):
    def test_faults(self):
        for ins in (0, 0x73, 0x1013 | (1 << 29), 0x00603023,
                    0x00003003, 0x30200073, 0x0020006f):
            task = program(ins)
            done = task.resume(1)
            self.assertEqual(done.frame().status, TRAP)
            self.assertEqual(done.frame().registers[0], 0)
        spin = program(0x0000006f)
        self.assertEqual(spin.resume(50).frame().ticks, 50)
        self.assertEqual(spin.resume(65536).frame().pc, ENTRY)
        for bad in (0, -1, 1 << 20, True):
            with self.assertRaises(Rejected):
                spin.resume(bad)

    def test_stack_and_shifts(self):
        # addi a0,zero,-2 / srai a1,a0,1 / srli a2,a0,63 / slt a3,a0,zero
        test = program(0xffe00513, 0x40155593, 0x03f55613, 0x000526b3)
        self.assertEqual(test.resume(4).frame().registers[10:14],
                         (2**64-2, 2**64-1, 1, 1))
        # A store to the first slot outside the stack cannot overwrite x31.
        for address in (TOP, TOP-7, TOP-8*475):
            state = bytearray(program(0x00013023).context)
            state[64:72] = pack("<Q", address)
            task = Task(program(0x00013023).code, bytes(32), bytes(state))
            self.assertEqual(task.resume(1).frame().status, TRAP)

    def test_encoding(self):
        job = program(0x0000006f)
        data = job.encode()
        self.assertEqual(Task.restore(data), job)
        for index in (0, 5, 54, 72, 128, 4096+16, 4096+48):
            broken = bytearray(data)
            broken[index] ^= 64
            with self.assertRaises(Rejected):
                Task.restore(bytes(broken))
        for bad in (data[:-1], data+b"\0"*4096, data[:4096], bytearray(data)):
            with self.assertRaises(Rejected):
                Task.restore(bad)

    def test_trap_trace(self):
        start = program(0x73)
        job, (packet, root) = start.chronicle(SOURCE, 1, 3)
        self.assertEqual(job.frame().status, TRAP)
        trace = Trace.load(SOURCE, packet, root)
        failure, = trace.assertions()
        self.assertEqual(Cursor(trace).move(failure.tick-2).frame(1, 0, 4096).memory,
                         start.context)


class Machine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder/"entry.ves").write_bytes(SOURCE)
            info = run(folder, "build", "entry.ves", "--codegen", "verified",
                       "--target", "riscv64-unknown-linux-gnu", "-o", "entry.elf")
            image = folder/"entry.elf"
            checked, lines = rv64(image.read_bytes(), info)
            image.chmod(0o700)
            result = subprocess.run(["qemu-riscv64", image], capture_output=True, check=True, timeout=15)
            cls.expected, = unpack("<Q", result.stdout)
            cls.job = Task.new(b"".join(bytes.fromhex(row.encoding) for row in lines),
                               blake3(SOURCE).digest())

    def test_resume(self):
        answer = self.job.resume(65536)
        self.assertEqual(answer.frame().word, self.expected)
        self.assertEqual((self.expected, answer.frame().status, answer.frame().exit), (42, EXIT, 0))
        self.assertEqual(self.job.resume(37).resume(65536), answer)
        with self.assertRaises(Rejected):
            answer.resume(1)
        traced, (packet, root) = self.job.chronicle(SOURCE, 2, 1024)
        self.assertEqual(traced, answer)
        trace = Trace.load(SOURCE, packet, root)
        self.assertFalse(trace.assertions())
        self.assertEqual(len(trace.events), answer.frame().ticks+1)
        view = Cursor(trace)
        for tick in (len(trace.events), 38, 2, 1, 19):
            expected = self.job.resume(tick-1) if tick > 1 else self.job
            self.assertEqual(view.move(tick).frame(2, 0, 4096).memory, expected.context)

    def test_switch_node(self):
        root = Path(self.enterContext(TemporaryDirectory()))/"pod"
        wallet = Wallet(Right.POD | Right.ADMIN)
        format_pod(root, wallet)
        with Pod(root, wallet) as pod:
            new = pod.create(1, 1, self.job.encode())
            active, before = advance(pod, new, 24)
            self.assertEqual(before.status, MORE)
            self.assertLess(before.registers[2], TOP)
            new_owner = pod.transfer(active, 2)
        with Pod(root, wallet) as pod:
            with self.assertRaises(PermissionError):
                advance(pod, active, 1)
            self.assertEqual(Task.restore(pod.load(new_owner)).frame(), before)
            final, after = advance(pod, new_owner, 65536)
            self.assertEqual(after.word, self.expected)
            self.assertEqual(Task.restore(pod.load(final)), self.job.resume(65536))


if __name__ == "__main__":
    unittest.main(verbosity=2)
