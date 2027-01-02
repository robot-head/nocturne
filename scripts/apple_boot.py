"""Build the m1n1 adapter and exercise its physical ABI on the Arm virt board."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

import apple_fast
import boot_abi
from native import compile_object
import ports
from rv64 import ROOT, require, zig

APPLE = ROOT/"nucleus/apple"
TEST = ROOT/"tests/apple"
IMPORTS = set("""
    adt adt_check_header adt_first_property_offset adt_get_property_count
    adt_get_reg adt_getprop adt_getprop_by_offset adt_is_compatible
    adt_next_property_offset adt_path_offset adt_path_offset_trace
    boot_args_addr boot_cpu_idx cur_boot_args dc_cvac_range heapblock_alloc
    ic_ivau_range next_stage smp_get_mpidr smp_get_release_addr smp_is_alive
    smp_set_wfe_mode
""".split())

EXPORTS = {
    "layout": ("words", "words", "buffer"),
    "register_map": ("bytes",),
    "controller": ("bytes", "u64", "u64", "word_buffer"),
    "irq": ("words", "word_buffer", "words", "word_buffer"),
    "shootdown": ("u64", "u64", "u64", "u64", "word_buffer"),
    "admit": ("bytes", "u64", "u64", "u64", "u64", "u64"),
}


def compile_stage1(work, m1n1=None):
    obj = compile_object(APPLE, work, "apple", EXPORTS, "aarch64-unknown-linux-gnu")
    boot_abi.check_manifests(work, "aarch64", ("apple",))
    cc = [*zig(), "cc", "-target", "aarch64-linux-gnu", "-mgeneral-regs-only",
          "-mstrict-align", "-mcpu=generic+v8_2a", "-ffreestanding", "-fno-stack-protector",
          "-nostdlib", "-fpic", "-ffunction-sections", "-fdata-sections",
          "-Wall", "-Wextra", "-Werror", "-g0", "-O2", "-I", APPLE]
    if m1n1:
        for include in ("sysinc", "src", "src/hv"):
            cc.extend(["-isystem", m1n1/include])
    else:
        cc.extend(["-DNOCTURNE_TEST_ADT", "-I", TEST])
    ld = [*zig(), "ld.lld", "-m", "aarch64elf", "--gc-sections"]
    adapter = work/"nocturne-m1n1.o"
    subprocess.run([*cc, "-c", APPLE/"adapter.c", "-o", work/"adapter.o"], check=True)
    subprocess.run([*ld, "-r", "-u", "nocturne_m1n1_prepare",
                    "--wrap=exit", "--wrap=write", work/"adapter.o", obj, "-o", adapter], check=True)
    symbols = subprocess.check_output(["nm", "-u", adapter], text=True)
    require({row.split()[-1] for row in symbols.splitlines()} == IMPORTS,
            "unexpected m1n1 imports: "+symbols)
    return obj, adapter, cc, ld


def build(work, m1n1, output):
    obj, adapter, cc, ld = compile_stage1(work, m1n1)
    apple_fast.exercise(work, obj, cc, ld)
    board = ports.compile_board(work, "aarch64")
    boot_abi.check_manifests(work, "aarch64", ("board",))
    for unit in ("gate", "start"):
        subprocess.run([*cc, "-c", TEST/(unit+".S"), "-o", work/("stage-start.o" if unit == "start" else "gate.o")], check=True)
    for source in (APPLE/"aic.c", TEST/"interrupts.c"):
        subprocess.run([*cc, "-mno-outline-atomics", "-c", source,
                        "-o", work/(source.stem+".o")], check=True)
    payload = ports.link(work, "aarch64", work/"payload.elf", board, False,
                         arm16=True, entry_objects=[work/"gate.o", obj, work/"aic.o",
                                                     work/"interrupts.o"])
    for flags in (["-DDAMAGE_PACKET"], ["-DDAMAGE_AIC"], ["-DAIC2"], []):
        stage1 = work/"stage.elf"
        subprocess.run([*cc, *flags,
                        "-c", TEST/"fixture.c", "-o", work/"fixture.o"], check=True)
        subprocess.run([*ld, "-static", "-z", "max-page-size=4096", "-T", TEST/"stage.ld",
                        work/"stage-start.o", work/"fixture.o", adapter, "-o", stage1], check=True)
        ports.boot_arm(payload, "max", False, arm16=True, stage1=stage1,
                       damaged=any("DAMAGE" in flag for flag in flags))
    print("AArch64 m1n1 fixture passed 27 stage-1 refusals and AIC v2/v3 handoffs")
    if output:
        shutil.copyfile(adapter, output)
        print(f"Stage-1 link object {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--m1n1", type=Path, help="m1n1 checkout with its upstream headers")
    parser.add_argument("--output", type=Path, help="save the stage-1 object built with --m1n1")
    args = parser.parse_args()
    if args.output and not args.m1n1:
        parser.error("--output requires real m1n1 headers")
    with tempfile.TemporaryDirectory() as scratch:
        build(Path(scratch), args.m1n1, args.output)


if __name__ == "__main__":
    main()
