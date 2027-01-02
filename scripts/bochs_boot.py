"""Build, check and export the Nocturne x86-64 serial boards for Bochs."""
from hashlib import sha256
import shutil
import subprocess

import bochs_runtime
from console_bundle import pack
from guest_vmx import BOARD
from rv64 import ROOT, require, zig


def reset(work, image):
    require(image.parent == work and image.name == "board.bin", "unexpected Bochs image")
    subprocess.run([*zig(), "cc", "-target", "x86_64-linux-gnu", "-ffreestanding", "-g0",
                    "-c", BOARD/"reset.S", "-o", work/"reset.o"], check=True)
    subprocess.run([*zig(), "ld.lld", "-m", "elf_x86_64", "-static", "--no-relax",
                    "--oformat", "binary", "-Ttext=0xf0000", work/"reset.o",
                    "-o", work/"reset.bin"], check=True)
    require((work/"reset.bin").stat().st_size == 65536, "wrong PC reset ROM size")


def configure(work, image, cpu, channel):
    reset(work, image)
    bochs_runtime.configure(work, cpu, channel)


def console(work, image, *, la57=False, commands=None):
    from console_boot import PROMPT, RETIRED
    reset(work, image)
    return bochs_runtime.console(work, PROMPT, RETIRED, la57=la57, commands=commands)


GUIDE = """Nocturne for Bochs 3 on Linux

Install Python 3.11 or newer, Bochs 3, the term plugin and the VGA BIOS.
On Debian 13 use the following command.

  sudo apt install python3 bochs bochs-term vgabios

From the nocturne directory, choose one of these serial machines.

  python3 -I x86_64/boot.py            Haswell, four-level paging
  python3 -I x86_64/boot.py --la57     Sapphire Rapids, five-level paging

Both machines retain PCID-tagged translations. Sapphire Rapids also
enables PKRU, CET user shadow stacks and indirect branch tracking.
The loader needs bochs-bin on PATH or BOCHS set to its absolute path.

At the vesh prompt try these commands.

  prism sysinfo
  frame put "evening star"
  prism vscan e
  exit

The offsets should be 0 and 2. The session lives in RAM with no
network, disk or display grants. The launcher checks the reset ROM
and board hashes and creates an isolated Bochs working directory.
You can inspect the build transcripts in x86_64/session*.txt and
check the complete file set with (cd x86_64 && sha256sum -c SHA256SUMS).
"""


def export(work, image, loader, output, archive):
    from console_boot import PROMPT, RETIRED, link_tasks, session_test
    folder = (output or ROOT/"build/bochs")/"x86_64"
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    reset(work, image)
    files.append(folder/"reset.bin")
    shutil.copyfile(work/"reset.bin", files[-1])
    for la57 in (False, True):
        if la57:
            image = link_tasks(work, "x86_64", 1, loader, bochs=True, la57=True)

        def run(arch, path, harts, commands):
            return bochs_runtime.console(work, PROMPT, RETIRED, la57=la57, commands=commands)

        trace = session_test("x86_64", image, 1, runner=run)
        require(b"Translation  PCID  INVPCID\n" in trace and
                (b"Isolation  CET SHSTK IBT\n" in trace) == la57,
                "incorrect Bochs CPU profile")
        suffix = "-la57" if la57 else ""
        files.append(folder/f"board{suffix}.bin")
        shutil.copyfile(image, files[-1])
        files.append(folder/f"session{suffix}.txt")
        files[-1].write_bytes(trace)
    digests = {p.name: sha256(p.read_bytes()).hexdigest() for p in files if p.suffix == ".bin"}
    launcher = folder/"boot.py"
    launcher.write_text("#!/usr/bin/env python3\n"+(ROOT/"scripts/bochs_runtime.py").read_text()
                        +f'\n\nif __name__ == "__main__":\n    main({digests!r}, {PROMPT!r}, {RETIRED!r})\n')
    launcher.chmod(0o755)
    files.append(launcher)
    manifest = folder/"SHA256SUMS"
    manifest.write_text("".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files))
    print(f"Bochs launcher {launcher}")
    if archive:
        digest = pack(archive, {"x86_64": [*files, manifest]}, readme=GUIDE)
        print(f"{digest}  {archive}")
