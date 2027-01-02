"""Package only the files exported by this build, including their checksums."""
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def guide(arches):
    commands = "\n".join(f"  sh {name}/boot.sh" for name in arches)
    sample = ""
    volumes = [name for name, files in arches.items() if any(p.name == "volume.py" for p in files)]
    if volumes:
        commands_ro = "\n".join(f"  python3 {a}/volume.py {a}/evening.oxbow" for a in volumes)
        example = volumes[0]
        sample = f"""
A Linux host with Python 3 can attach an Oxbow volume. Choose one board.
Check the archive before starting. Copy the example before editing it.

{commands_ro}

Try 'oxbow get welcome', 'oxbow load greeting' and 'prism vscan e'.
Use 'exit' before opening the image in another process. To save changes
to your own copy, start a new session with the write grant.

  cp {example}/evening.oxbow my.oxbow
  python3 {example}/volume.py my.oxbow --write-volume

Then try 'frame put dusk', 'oxbow save note' and 'oxbow checkpoint'.
Reopen my.oxbow with the read-only launcher to check 'oxbow get note'.
The write grant covers the entire image. Only use disposable data here.
"""
    graphical = [name for name, files in arches.items() if any(p.name == "FONT.txt" for p in files)]
    edition, usage = "Serial", ""
    if any(p.name == "boot-16k.sh" for p in arches.get("aarch64", ())):
        usage = """
For 16 KiB AArch64 translation, use 'sh aarch64/boot-16k.sh' with the
QEMU max CPU. Look for TG0=16KiB before the prompt. This variant runs
the same shell and worker without device grants. The default boot.sh
and volume.py launchers use 4 KiB pages.
"""
    if any(p.name == "boot-m1n1.sh" for p in arches.get("aarch64", ())):
        usage += """
Use 'sh aarch64/boot-m1n1.sh' to try the firmware handoff in QEMU virt.
The stage-1 fixture starts a relocated 16 KiB kernel and a 24 MHz timer.
Pass --sprr to check the supervisor's permission-mask changes against
the live page tables using a simulated Apple register bank. QEMU enforces
standard Arm page permissions in both cases.
It uses a simulated device tree, GIC and PL011. These files are only
for QEMU. Never install them as Apple firmware or an iBoot payload.
"""
    if any(p.name == "boot-la57.sh" for p in arches.get("x86_64", ())):
        usage += """
For five-level paging, run 'sh x86_64/boot-la57.sh' with the QEMU max
CPU. Look for PML5 at boot and in 'prism sysinfo'. The default boot.sh
and volume.py launchers continue to use PML4.
"""
    if graphical:
        edition = "Display"
        keyboards = [name for name in graphical if any(
            p.name == "boot.sh" and b"virtio-keyboard-" in p.read_bytes() for p in arches[name])]
        keys = ("Type directly in the QEMU window (US keyboard) on " + ", ".join(keyboards) + ".\n"
                "F12 inspects a snapshot of the console's capabilities. Press F12 again\n"
                "to return. Serial stays live. Do not enter secrets in this view.\n"
                if keyboards else "")
        usage = f"""
A 1024x512 QEMU window displays the guest terminal. Use a QEMU build
that supports ramfb. Serial input in the launching terminal stays live.
{keys}Use Ctrl-C to cancel a command, Ctrl-D at an empty prompt to shut down.
To run with no window, set NOCTURNE_HEADLESS=1 in the environment.
Each board's FONT.txt contains the license for the glyph atlas.

To see overlapping matches and a plot of match counts, enter

  frame put "evening star, evening sky"
  vscan e |>> conduit --grid
  vscan e |>> conduit --plot
"""
    return f"""Nocturne 0.1.0   {edition} edition

On Linux install the QEMU system emulator for one of these architectures.
For all three boards on Ubuntu 24.04, use

  sudo apt install qemu-system-misc qemu-system-arm qemu-system-x86

Unzip the archive, open the nocturne directory in a terminal and choose
one launcher. You do not need Vesper, Zig, KVM or a cross compiler.

{commands}
{usage}
The default launchers use 128 MiB RAM, a serial terminal and no network
or disk. Type 'help' to see the serial subset of Vesh and Prism.
Press Tab for completions. Ctrl-C cancels a line and Ctrl-D exits at
an empty prompt.

  prism sysinfo
  frame put "evening star"
  prism vscan e
  vscan e |> vtop --by=@offset --limit=1
  vscan e |>> vrel --field=@offset --ge=2 --count --sum=offset
  prism vwire --format=hex
  prism vpatch --offset=0 --width=1 --value=69
  prism vwire --width=1
  prism pulse-top
  frame unmap
  prism ps-cap
  frame map
  frame show
  exit

At a fresh prompt try 'frame put dusk' and 'folio'. Type ' sky', then
press Ctrl-O to apply. 'frame show' should print 'dusk sky'. Ctrl-C
discards a draft. Ctrl-Z and Ctrl-Y undo and redo. Use Ctrl-B/F to move
left/right and Ctrl-P/N for up/down. Ctrl-L prints the line and cursor.
Edits are in memory until you run 'oxbow save FILE' on a writable volume.

To read a small HTML document in the isolated worker, enter

  frame put "<h1>Evening</h1><p>Welcome to Nocturne.</p>"
  lumen

Use 'lumen 2' to request the next page of a longer document. Scripts
and external resources stay inactive. 'frame show' shows the source.

From inside each architecture directory, run 'sha256sum -c SHA256SUMS'
to check for changed files. These checksums do not authenticate the
publisher. session.txt records an actual boot. Tick counts vary.
{sample}"""


def _entry(archive, name, data, executable=False):
    info = ZipInfo("nocturne/"+name)
    info.create_system = 3
    info.external_attr = (0o100755 if executable else 0o100644) << 16
    archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)


def compiler_info():
    """Keep CI's verified release with the download, including the EFI disk."""
    selection = os.environ.get("NOCTURNE_VESPER_RELEASE")
    if selection is None:
        return ""
    from vesper_release import host, read_selection
    release = read_selection(selection)
    compiler = Path(os.environ.get("VESPER", "")).resolve()
    if compiler.name != "vesper" or compiler.parent.name != f"{release.folder}-{release.sha256}":
        raise ValueError("Vesper compiler does not match the selected release")
    return (f"\nBuilt with Vesper {release.tag}\n"
            f"Vesper revision  {release.revision}\n"
            f"{host().label} compiler archive SHA-256  {release.sha256}\n")


def pack(output, images, *, readme=None):
    """Fail before replacing a prior archive if any boot artifact changed."""
    output = Path(output)
    if output.suffix.lower() != ".zip" or not images:
        raise ValueError("expected a .zip destination and at least one image")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        target = Path(tmp)/"release.zip"
        with ZipFile(target, "w") as archive:
            instructions = guide(images) if readme is None else readme
            _entry(archive, "README.txt", (instructions + compiler_info()).encode())
            for arch, files in images.items():
                manifest = files[-1]
                if manifest.name != "SHA256SUMS":
                    raise ValueError("missing export manifest")
                expected = []
                for path in files[:-1]:
                    data = path.read_bytes()
                    expected.append(f"{sha256(data).hexdigest()}  {path.name}\n")
                    _entry(archive, arch+"/"+path.name, data,
                           path.name in ("volume.py", "boot.sh", "boot-16k.sh", "boot-m1n1.sh",
                                         "boot-la57.sh", "boot.py"))
                contents = "".join(expected).encode()
                if manifest.read_bytes() != contents:
                    raise ValueError(f"{arch} images changed during packaging")
                _entry(archive, arch+"/SHA256SUMS", contents)
        with ZipFile(target, "r") as archive:
            if archive.testzip() is not None:
                raise ValueError("ZIP integrity check failed")
        digest = sha256(target.read_bytes()).hexdigest()
        os.replace(target, output)
    return digest
