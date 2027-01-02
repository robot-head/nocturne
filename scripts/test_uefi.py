"""Check the actual disk, stand-alone launcher and firmware refusal path."""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from zlib import crc32

import efi_disk
import efi_slots as slots
import uefi
import uefi_boot as boot

ARCHIVE = None
if __name__ == "__main__" and len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
    ARCHIVE = Path(sys.argv.pop(1))


class Efi(unittest.TestCase):
    def generation(self, original, number):
        def file_entry(cluster, name):
            at = efi_disk.DATA+(cluster-2)*efi_disk.CLUSTER+64
            self.assertEqual(original[at:at+11], name)
            start, size = struct.unpack_from("<HI", original, at+26)
            return efi_disk.DATA+(start-2)*efi_disk.CLUSTER, size
        first, length = file_entry(3, b"BOOTX64 EFI")
        base, count = file_entry(4, b"NOCTURNEBIN")
        self.assertEqual(count, 0x540000)
        self.assertGreaterEqual(base, first+length)
        uefi.inspect(original[first:first+length])
        self.assertEqual(original[base+0x540000:], bytes(len(original)-base-0x540000))
        return slots.Generation(number, original[first:first+length], original[base:base+count]), base

    def test_gpt(self):
        fat = efi_disk.assemble(bytes(1024), bytes(0x540000))
        disk = slots.gpt(fat)
        end = len(disk)//512-1
        self.assertEqual(disk[510:512], b"\x55\xaa")
        self.assertEqual(disk[450], 0xee)
        self.assertEqual(struct.unpack_from("<II", disk, 454), (1, end))
        self.assertEqual(disk[512*efi_disk.FIRST:len(fat)], fat[512*efi_disk.FIRST:])
        for here, peer, base in ((1, end, 2), (end, 1, end-32)):
            header = bytearray(disk[here*512:here*512+92])
            self.assertEqual(header[:8], b"EFI PART")
            check, = struct.unpack_from("<I", header, 16)
            struct.pack_into("<I", header, 16, 0)
            self.assertEqual(crc32(header), check)
            self.assertEqual(struct.unpack_from("<4Q", header, 24), (here, peer, 34, end-33))
            table = disk[base*512:(base+32)*512]
            self.assertEqual(struct.unpack_from("<QIII", header, 72), (base, 128, 128, crc32(table)))
            self.assertEqual(table, disk[1024:34*512])
            self.assertEqual(table[:32], slots.ESP+slots.PARTITION)
            self.assertEqual(struct.unpack_from("<QQ", table, 32), (efi_disk.FIRST, len(fat)//512-1))
        for bad in (True, 0, -1, 4097):
            with self.assertRaisesRegex(ValueError, "generation"):
                slots.Generation(bad, b"", b"").files()

    @unittest.skipUnless(ARCHIVE, "supply the UEFI ZIP to test BootNext and watchdog recovery")
    def test_slots(self):
        tmp = Path(self.enterContext(TemporaryDirectory()))
        with ZipFile(ARCHIVE) as archive:
            stable, _ = self.generation(archive.read("nocturne/x86_64/"+boot.IMAGE), 7)
        with self.assertRaisesRegex(ValueError, "already selected"):
            slots.disk(tmp, stable, stable)

        def start(loader, payload):
            trial = slots.Generation(12, loader, payload)
            path = tmp/"ab.img"
            path.write_bytes(slots.disk(tmp, stable, trial))
            return slots.exercise(path, tmp, 7, 12)

        selected, data = start(stable.loader, stable.board)
        self.assertEqual(selected, 12)
        self.assertEqual(data.count(b"Nocturne: UEFI image loaded"), 1)
        # The trial loader's CRC check rejects this damaged copy.
        selected, data = start(stable.loader, bytes(len(stable.board)))
        self.assertEqual(selected, 7)
        self.assertEqual(data.count(b"Nocturne: board image rejected"), 1)
        # A matched test-only payload stops after ExitBootServices. The actual
        # watchdog must reset the VM and BootNext must have been consumed.
        stalled = b"\xfa\xf4\xeb\xfd".ljust(len(stable.board), b"\0")  # cli / hlt / jmp hlt
        args = [f"-DIMAGE_BYTES={len(stalled)}", f"-DIMAGE_CRC={crc32(stalled)}u", "-DENTRY=0x100000"]
        uefi.application(tmp, "loader", args, tmp/"stall.efi")
        selected, data = start((tmp/"stall.efi").read_bytes(), stalled)
        self.assertEqual(selected, 7)
        self.assertEqual(data.count(b"Nocturne: UEFI image loaded"), 2)
        self.assertNotIn(b"board image rejected", data)

    def test_vectors(self):
        def event(i):
            return (f"pci_nvme_irq_msix raising MSI-X IRQ vector {i}\n"
                    f"vtd_ir_remap_msi_req addr {0xfee00010 + i*32:#x} data 0x0\n"
                    f"vtd_ir_remap index {i} trigger 0 vector {224+i} deliver 0 dest 0x0 mode 0\n").encode()
        uefi.check_vectors(event(0), 0)
        trace = event(0)*4 + event(1)*2
        uefi.check_vectors(trace, 2)
        for altered in (trace + event(1), event(0)*6, event(1)*2 + event(0)*4,
                        trace.replace(b"225", b"224"), trace.replace(b"dest 0x0", b"dest 0x1"),
                        trace.replace(b"0xfee00030", b"0xfee00000"), trace.replace(b"data 0x0", b"data 0x1")):
            with self.assertRaises(ValueError):
                uefi.check_vectors(altered, 2)

    def test_geometry(self):
        payload = bytes(0x540000)
        with self.assertRaises(ValueError):
            efi_disk.assemble(bytes(49153), payload)
        with self.assertRaises(ValueError):
            efi_disk.assemble(bytes(3584), payload[:-1])
        raw = efi_disk.assemble(bytes(2048), payload)
        self.assertEqual(raw[510:512], b"\x55\xaa")
        self.assertEqual(raw[450], 0xef)
        start, sectors = struct.unpack_from("<II", raw, 454)
        self.assertEqual((start+sectors)*512, len(raw))
        partition = memoryview(raw)[start*512:]
        self.assertEqual(partition[510:512], b"\x55\xaa")
        sector, cluster, reserved, copies, roots, count, media, size = struct.unpack_from(
            "<HBHBHHBH", partition, 11)
        self.assertEqual((sector, count, media, copies), (512, sectors, 0xf8, 2))
        fat = partition[reserved*sector:(reserved+size)*sector]
        self.assertEqual(fat, partition[(reserved+size)*sector:(reserved+2*size)*sector])
        data = (reserved+size*copies)*sector+roots*32
        clusters = (len(partition)-data)//(cluster*sector)
        self.assertTrue(4085 <= clusters < 65525 and 2*(clusters+2) <= len(fat))
        self.assertEqual(struct.unpack_from("<5H", fat), (0xfff8, 0xffff, 0xffff, 0xffff, 0xffff))

    @unittest.skipUnless(ARCHIVE, "supply the UEFI ZIP to run the firmware tests")
    def test_launch(self):
        tmp = Path(self.enterContext(TemporaryDirectory()))
        names = [boot.IMAGE, *boot.NVME, "evening.oxbow", "boot.py", "session.txt", "SHA256SUMS"]
        with ZipFile(ARCHIVE) as archive:
            self.assertEqual(archive.namelist(), ["nocturne/README.txt"]+
                             ["nocturne/x86_64/"+name for name in names])
            if selected := os.environ.get("NOCTURNE_VESPER_RELEASE"):
                self.assertIn(json.loads(selected)["revision"].encode(),
                              archive.read("nocturne/README.txt"))
            self.assertIsNone(archive.testzip())
            archive.extractall(tmp)
        (tmp/"nocturne").rename(tmp/"copy,1")
        folder = tmp/"copy,1/x86_64"
        expected = "".join(f"{sha256((folder/n).read_bytes()).hexdigest()}  {n}\n" for n in names[:-1])
        self.assertEqual((folder/"SHA256SUMS").read_text(), expected)
        disk = folder/boot.IMAGE
        original = disk.read_bytes()
        crc = sha256(original).digest()
        _, base = self.generation(original, 1)
        command = [sys.executable, "-I", str(folder/"boot.py")]
        live = subprocess.run(command, cwd=tmp, capture_output=True, timeout=330,
                              input=b'frame put "<p>firmware</p>"\nlumen\nprism pulse-top\nexit\n')
        self.assertEqual(live.returncode, 0, live.stderr)
        self.assertTrue(live.stdout.startswith(b"UEFI  extents="))
        self.assertIn(b"ACPI  enabled=1  ECAM=1  DRHD=1\n", live.stdout)
        self.assertIn(b"PCIe  q35=1  NVMe=0\n", live.stdout)
        self.assertIn(b"Lumen  frame  page=1/1\n| firmware\n", live.stdout)
        self.assertIn(b"preemptions=", live.stdout)
        self.assertTrue(live.stdout.endswith(boot.RETIRED))
        self.assertEqual(sha256(disk.read_bytes()).digest(), crc)
        # Discovery of a second disk is independent of its access grant.
        data = tmp/"data.raw"
        data.write_bytes(bytes(64*4096))
        devices = ["-drive", f"if=none,id=box,format=raw,readonly=on,file={str(data).replace(',', ',,')}",
                   "-device", "nvme,serial=TEST,addr=05.0,drive=box"]
        fallback = boot.run(disk, b"prism sysinfo\noxbow info\n", iommu=False, devices=devices)
        self.assertIn(b"DRHD=0\n", fallback)
        self.assertIn(b"PCIe  q35=1  NVMe=1\n", fallback)
        self.assertIn(b"volume unavailable", fallback)
        self.assertIn(b"Selector: 129\n", fallback)

        # Check both independent boundaries. First the offline manifest,
        # then the loader itself, before it can transfer control.
        with disk.open("r+b") as stream:
            stream.seek(base+4096)
            stream.write(bytes([original[base+4096] ^ 1]))
        changed = subprocess.run(command, cwd=tmp, capture_output=True, timeout=10, input=b"")
        self.assertNotEqual(changed.returncode, 0)
        self.assertIn(b"changed UEFI image", changed.stderr)
        args = boot.command(disk, tmp)
        with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE) as process:
            try:
                rejected = boot.until(process, b"Nocturne: board image rejected")
                self.assertNotIn(boot.PROMPT, rejected)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()

    @unittest.skipUnless(ARCHIVE, "supply the UEFI ZIP to run the storage tests")
    def test_nvme(self):
        from guest_disk import attach
        from oxbow import Volume
        tmp = Path(self.enterContext(TemporaryDirectory()))
        with ZipFile(ARCHIVE) as archive:
            archive.extractall(tmp)
        folder = tmp/"nocturne/x86_64"
        sample = folder/"evening.oxbow"
        note = tmp/"writable,copy.oxbow"
        original = sample.read_bytes()
        note.write_bytes(original)
        launcher = [sys.executable, "-I", str(folder/"boot.py")]

        def run(*args, inputs=b"", ok=True):
            result = subprocess.run([*launcher, *args], cwd=tmp, input=inputs, capture_output=True,
                                    timeout=330 if ok else 10)
            if ok:
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(b"PCIe  q35=1  NVMe=1\n", result.stdout)
                self.assertIn(b"VT-d  scalable=1  QI=1  IR=1  NVMe=00:05.0\n", result.stdout)
                self.assertIn(b"MSI-X  admin=224  io=225  APIC=0\n", result.stdout)
                self.assertTrue(result.stdout.endswith(boot.RETIRED))
            else:
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(boot.PROMPT, result.stdout)
            return result

        run("--write-volume", ok=False)
        run("--volume", folder/boot.IMAGE, ok=False)
        link = tmp/"link.oxbow"
        link.symlink_to(note)
        run("--volume", link, "--write-volume", ok=False)
        with attach(note, arch="x86_64", nvme=True):
            run("--volume", note, ok=False)
        read = run("--volume", sample, inputs=b'oxbow get greeting\noxbow put note secret\n')
        self.assertIn(b"\nevening star\n", read.stdout)
        self.assertIn(b"volume read only", read.stdout)
        self.assertEqual(sample.read_bytes(), original)
        edit = run("--volume", note, "--write-volume",
                   inputs=b'oxbow load greeting\nfolio\n sky\x0foxbow save message\n')
        self.assertIn(b"committed generation=", edit.stdout)
        with Volume(note, background=False) as fs:
            self.assertEqual(fs.read("message"), b"evening star sky")
        again = run("--volume", note, inputs=b'oxbow get message\n')
        self.assertIn(b"\nevening star sky\n", again.stdout)
        self.assertEqual(sample.read_bytes(), original)

        # QEMU delays the second page write by up to four seconds. This
        # exercises IRQ waiting across a host storage stall without
        # relaxing the checks on either completion or durable readback.
        slow = tmp/"slow.oxbow"
        slow.write_bytes(original)
        with attach(slow, arch="x86_64", nvme=True, writable=True) as (devices, fds):
            at = devices.index("-device")
            self.assertIn("drive=oxbow,", devices[at+1])
            devices[at+1] = devices[at+1].replace("drive=oxbow,", "drive=delayed,")
            devices[at:at] = ["-object", "throttle-group,id=slow,x-bps-write=1024",
                              "-blockdev", "driver=throttle,node-name=delayed,throttle-group=slow,file=oxbow"]
            result = boot.run(folder/boot.NVME[1], b"oxbow put note twilight\n", devices=devices, fds=fds)
        self.assertIn(b"committed generation=", result)
        self.assertNotIn(b"deadline expired", result)
        with Volume(slow, background=False) as fs:
            self.assertEqual(fs.read("note"), b"twilight")

        # Even a rewritten text manifest cannot turn an RO selection
        # into the program built with write authority.
        ro, rw = (folder/name for name in boot.NVME)
        # Storage-granted guests must stop before the first command when
        # DMAR is absent or the emulated remapper is legacy-only.
        for reason, extra in ((b"routing", []),
                              (b"features", ["-device", "intel-iommu,aw-bits=39,intremap=on"])):
            with attach(note, arch="x86_64", nvme=True) as (devices, fds):
                args = boot.command(ro, tmp, iommu=False)
                result = subprocess.run([*args, *extra, *devices], pass_fds=fds, input=b"",
                                        timeout=120, capture_output=True)
            self.assertEqual(result.returncode, 65, result.stderr)
            self.assertIn(b"VT-d  stopped at "+reason+b"!", result.stdout)
            self.assertNotIn(boot.PROMPT, result.stdout)

        old = sha256(ro.read_bytes()).hexdigest()
        ro.write_bytes(rw.read_bytes())
        manifest = folder/"SHA256SUMS"
        manifest.write_text(manifest.read_text().replace(old, sha256(ro.read_bytes()).hexdigest()))
        result = run("--volume", sample, ok=False)
        self.assertIn(b"changed UEFI image", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
