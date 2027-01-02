"""Exercise PCID, INVPCID, CET, task switches and legacy CPUs in Bochs 3."""
from pathlib import Path
import tempfile

from bochs_boot import configure, console
import console_boot as boot
from guest_vmx import emulate
from native import Library
import ports
from rv64 import ROOT, SPLASH, require


def verify(work, board, cpu, la57, tagged, pku, cet=False):
    image = ports.link(work, "x86_64", work/"board.elf", board, False, bochs=True, la57=la57)
    configure(work, image, cpu, "mode=file, dev=serial")
    trace = emulate(work, 45)
    expected = SPLASH.read_bytes()+f"Nocturne  x86-64  IDT  PML{5 if la57 else 4}\n".encode()
    if tagged:
        expected += b"Translation  PCID  INVPCID\n"
    if pku:
        expected += b"Isolation  PKRU\n"
    if cet:
        expected += b"Isolation  CET SHSTK IBT\n"
    expected += b"Init  CPL3 capability, unmap, RX and timer checks passed\n"+boot.RETIRED
    require(trace == expected, f"{cpu} returned {trace[-210:]!r}")
    print(cpu, "passed CPL3 faults, unmap and timer")


def switches(work, image, la57):
    # Both tasks run at 0x400000. A stale translation for that address
    # must not let either task execute the other's code. Revoke the
    # donation between scans without disturbing its backing frame.
    trace = console(work, image, la57=la57, commands=(
        b"prism sysinfo\nframe put ababa\nvscan aba\nframe unmap\nframe show\n"
        b"frame map\nframe show\nvscan ba |> vtop --tail --limit=1\nprism pulse-top\n"
        b"vscan aba |> vrel --field=@offset --ge=1 --count --sum=length\n"))
    require(b"Translation  PCID  INVPCID\n" in trace and
            (b"Isolation  CET SHSTK IBT\n" in trace) == la57 and
            (b"Image:    Astral client + search worker  CET SHSTK IBT\n" in trace) == la57 and
            f"ISA:      x86_64  PML{5 if la57 else 4}  CPL3\n".encode() in trace and
            b"matches=2 0 2\n" in trace and b"frame unavailable\n" in trace and
            b"frame show\nababa\n" in trace and b"matches=1 3\n" in trace and
            b"replies=7\n" in trace and b'{"count":1,"sum":3}\n' in trace,
            f"bad PCID session {trace[-700:]!r}")
    print("PML5" if la57 else "PML4", "passed private client and worker roots")

    if la57:
        # Exercise all built-in console paths with IBT enabled. Dense
        # integer matches may otherwise become unmarked jump tables.
        def run(arch, path, harts, commands):
            return console(work, path, la57=True, commands=commands)

        boot.session_test("x86_64", image, 1, runner=run)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        work = base/"x86_64"
        loader = Library(ROOT/"astral/loader", base, "check", {"capsule": ["u64", "bytes"]})
        boot.build(work, "x86_64", 1, loader, bochs=True)
        board = work/"board.o"
        verify(work, board, "core2_penryn_t9600", False, False, False)
        verify(work, board, "corei7_haswell_4770", False, True, False)
        verify(work, board, "tigerlake", False, True, True, True)
        verify(work, board, "sapphire_rapids", True, True, True, True)
        for la57 in (False, True):
            image = boot.link_tasks(work, "x86_64", 1, loader, bochs=True, la57=la57)
            switches(work, image, la57)


if __name__ == "__main__":
    main()
