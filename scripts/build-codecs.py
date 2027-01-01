"""Build an import-free media reactor with pinned, unmodified upstream sources."""
import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

from rv64 import ROOT
from wasm_plan import engine, plan, require
from wasm_reactor import interface
import wasmtime as wasm

BASE = "https://deb.debian.org/debian/pool/main/"
SOURCES = {
    "webp": ("libw/libwebp/libwebp_1.6.0.orig.tar.gz", 4296070,
             "e4ab7009bf0629fd11982d4c2aa83964cf244cffba7347ecd39019a9e38c4564"),
    "ogg": ("libo/libogg/libogg_1.3.6.orig.tar.xz", 439952,
            "5c8253428e181840cd20d41f3ca16557a9cc04bad4a3d04cce84808677fa1061"),
    "av1": ("d/dav1d/dav1d_1.6.0.orig.tar.xz", 1063196,
            "bf6e056c1260cd0de03bacc41a49c738809750c7c3544ec2629070dc512562b7"),
    "hb": ("h/harfbuzz/harfbuzz_14.4.0+ds.orig.tar.xz", 19732908,
           "3542659ee10c06c59e5de9209ba72d5453300a1c66b5afede2f21bc60ffc0735"),
}
AV1 = """#define CONFIG_8BPC 1
#define CONFIG_16BPC 0
#define CONFIG_LOG 0
#define HAVE_ASM 0
#define ARCH_X86 0
#define ARCH_X86_64 0
#define HAVE_POSIX_MEMALIGN 1
#define HAVE_UNISTD_H 0
#define STACK_ALIGNMENT 16
"""
ZIG = [sys.executable, "-m", "ziglang"]
FLAGS = ["-target", "wasm32-wasi", "-Oz", "-ffunction-sections", "-fdata-sections",
         "-fno-stack-protector", "-DNDEBUG"]


def unpack(tmp, source, cache):
    path, length, expected = source
    dest = cache/Path(path).name
    if not dest.exists():
        with urllib.request.urlopen(BASE+path, timeout=120) as stream:
            data = stream.read(length+1)
        require(len(data) == length and sha256(data).hexdigest() == expected)
        with dest.open("xb") as f:
            f.write(data)
    require(dest.stat().st_size == length)
    with dest.open("rb") as stream:
        require(sha256(stream.read()).hexdigest() == expected)
        stream.seek(0)
        with tarfile.open(fileobj=stream) as files:
            root = Path(files.next().name)
            require(len(root.parts) == 1 and root.name not in ("", "..", "/"))
            # Only portable sources, headers and licenses. No project scripts run.
            for member in files:
                name = Path(member.name)
                if not member.isfile() or ".." in name.parts or name.parts[0] != root.name:
                    continue
                if name.parts[1] in ("src", "include", "COPYING", "PATENTS", "AUTHORS"):
                    files.extract(member, tmp, filter="data")
    return root


def build(tmp, cache):
    require(subprocess.check_output([*ZIG, "version"]).strip() == b"0.14.1")
    roots = {name: unpack(tmp, record, cache) for name, record in SOURCES.items()}
    av, web, hb = roots["av1"], roots["webp"], roots["hb"]/"src"
    includes = [Path("inc"), av, av/"include", web, roots["ogg"]/"include", hb]
    inc = tmp/"inc"
    (inc/"ogg").mkdir(parents=True)
    (inc/"config.h").write_text(AV1)
    (inc/"vcs_version.h").write_text('#define DAV1D_VERSION "1.6.0"\n')
    (inc/"ogg/config_types.h").write_text("#include <stdint.h>\n"+"".join(
        f"typedef {t}_t ogg_{t}_t;\n" for n in (16, 32, 64) for t in (f"int{n}", f"uint{n}")))
    cc = [*ZIG, "cc", *FLAGS, *("-I"+str(i) for i in includes)]

    def run(args):
        subprocess.run(args, cwd=tmp, check=True, timeout=1800)

    print("Compiling HarfBuzz", flush=True)
    run([*ZIG, "c++", *FLAGS, "-std=c++17", "-fno-exceptions", "-fno-rtti", "-DHB_TINY",
         "-include", "cerrno", "-c", hb/"harfbuzz.cc", "-o", "hb.o"])
    print("Compiling the media adapters, dav1d, libogg and libwebp", flush=True)
    kinds = {
        "dsp": "alpha_processing cpu dec dec_clip_tables filters lossless rescaler upsampling yuv",
        "utils": ("bit_reader_utils color_cache_utils filters_utils huffman_utils palette "
                  "quant_levels_dec_utils random_utils rescaler_utils thread_utils utils"),
    }
    paths = [ROOT/"lumen/codecs"/f for f in ("reactor.c", "single.c")]
    for folder in (av/"src", web/"src/dec", roots["ogg"]/"src"):
        paths.extend(f.relative_to(tmp) for f in sorted((tmp/folder).glob("*.c")))
    paths.extend(web/"src"/d/(name+".c") for d, names in kinds.items() for name in names.split())
    objects = []
    for i, path in enumerate(paths):
        name = f"file{i}.o"
        flags = ["-DBITDEPTH=8"] if path.name.endswith("_tmpl.c") else []
        run([*cc, *flags, "-c", path, "-o", name])
        objects.append(name)
    run([*cc, "-mexec-model=reactor", "-Wl,-z,stack-size=1048576", "-Wl,--max-memory=67108864",
         "-Wl,--strip-all", *objects, "hb.o", "-o", "lumen-codecs.wasm"])
    output = tmp/"lumen-codecs.wasm"
    binary = output.read_bytes()
    module = plan(binary)
    with engine() as host, wasm.Module(host, binary) as compiled:
        require(interface(compiled))
    notices = ROOT/"build/codec-licenses"
    notices.mkdir(exist_ok=True)
    for folder in roots.values():
        for doc in ("AUTHORS", "COPYING", "PATENTS"):
            if (tmp/folder/doc).is_file():
                shutil.copyfile(tmp/folder/doc, notices/(folder.name+"-"+doc))
    output.replace(ROOT/"build"/output.name)
    print(output.name, module.digest, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT/"build/codec-sources")
    cache = parser.parse_args().cache.resolve()
    cache.mkdir(parents=True, exist_ok=True)
    (ROOT/"build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as work:
        build(Path(work), cache)
