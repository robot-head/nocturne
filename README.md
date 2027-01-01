# Nocturne

**A Certificate-Checked Modal Framekernel in Vesper**

Architecture and formal design manuscript, December 2026. This is a research/design specification, not a claim of a released kernel or an independently verified implementation.

- **[Read the manuscript website](https://robot-head.github.io/nocturne/)**
- **[Compiled PDF](nocturne.pdf)** — 47 pages, 12 chapters, 77 reference entries
- **[Buildable Typst source](nocturne-vesper-os-manuscript.typ)**
- **[Original supplied text](nocturne_vesper_os_manuscript_typ.txt)** — byte-for-byte preserved

The manuscript spans modal ownership and hardware state, scoped regions and lexical effects, asynchronous I/O, Vesh, Astral, VesperGlass, Lumen, distributed CXL pods and certificate-backed verification. See the [Vesper language repository](https://github.com/robot-head/vesper) for the language context.

## Build and test from Vesper main

On Linux, install Git LFS and Bazelisk as `bazel`. The upstream self-hosted
`//:vesper_shipped` target reserves 24 GiB. The [RV64 guide](nucleus/rv64/README.md)
lists the assembler and emulator requirements.

```sh
VESPER=$(sh scripts/build-vesper.sh) || exit 1
export VESPER
sh scripts/test-all.sh
```

The build resolves [Vesper main](https://github.com/robot-head/vesper/tree/main)
each time and caches a detached checkout by commit. Use `--locked` to rebuild
the [recorded revision](tools/vesper.rev) or `--source` to fetch the sources
and LFS seed without running Bazel. Set `NOCTURNE_CACHE` to change the cache
location. You can also supply `VESPER` directly. Every test runs locally.

## Nucleus

`nucleus/` is a dependency-free Vesper package implementing the bounded software custody layer described in manuscript §§1.3, 2.1–2.3, 3.1–3.2, 4.1 and 5.1. Its `capability_ceiling = []` omits ambient allocation and external host effects.

- Provision a validated physical extent of 1–64 4 KiB frames, with a nonzero region identity and recognized read/write/execute rights.
- Select the lowest free frame using a bit scan, move its linear token out of the pool, attenuate rights without escalation, return tokens only to their original pool, and refuse pool retirement with outstanding frames.
- Delegate disjoint masks from a donated, 64-slot capability derivation tree. Bind each operation to its region, owner and nonwrapping generation. Revoke whole subtrees only when all their frames are back. The optional per-task selector index rotates donated cells under `@fip`.
- Decode closed syscall words, scale Q32 timer ticks with saturation, and keep nested interrupt guards pinned and linear.
- Index 16-leaf translation blocks by a bit-sliced Sv48 radix, a two-bank cuckoo table with overflow stash, or a sorted flat map. Compare architectural mappings exactly, independently of physical slot order.
- Move a frame into a mapping, quarantine both slot and address at unmap, and recover the original frame only after matching the root incarnation, mapping serial, slot, address, ASID and each affected hart exactly once.
- Escrow frames in a 16-entry DMA queue. A matching CQE or queue drain permits removal of the IOVA. An independent IOTLB fence releases the frame. A timed-out task receives no notification. The linear transfer holds its frame while a fission handler resumes or reaps the 24-byte notification cell.

Run the reproducible positive and negative controls from the repository root using a current Vesper compiler and Python 3 (for strict lint-report validation):

```sh
VESPER=/path/to/vesper sh scripts/test-nucleus.sh
```

The script checks package-wide typed lint, runs an external boot-map consumer, and exercises the donated tree and private custody operations in the evaluator, JIT and native executable. Test-only destructors and fault injection live under `tests/`. The negative controls require the expected diagnostic for lost, moved or duplicated authority, reversed IRQ restoration, and external access to private constructors.

The runtime checks in the Nucleus complement the erased proof-only lineage definitions. Boot must supply non-overlapping ranges and unique region identities. The trusted trap path must supply the current actor. The architecture adapter must remove mappings and authenticate hardware completions. The replay does not establish a hardware or machine-code proof.

### Lexical translation models

The [engines package](engines/src/lib.ves) implements `MmuEngine` for
`VSpace` with three named models, distinct cursor types and a linear
shootdown. Each delegates to the nucleus table algorithms. These software
cursors confer no frame authority. The RV64 board uses Sv48.

Run `sh scripts/test-engines.sh` to exercise model selection, cross-brand
rejection and delayed reuse. Vesper excludes the generated dispatch bodies
from ordinary lint. The script matches the exact 45 excluded source ranges
and repeats typed lint on those methods as ordinary functions with explicit
receivers. The [quotient contract](contracts/vspace.ves) runs in the source
evaluator and rejects an observer that leaks hidden rehash history. The
native receipt verifier currently supports a smaller Boolean fragment.
Mapping equality in the nucleus always compares the actual entries.

## Boot the kernel

The [RV64 board](nucleus/rv64/README.md) boots a freestanding Sv48 kernel
and unprivileged acceptance task in QEMU. It exercises real traps, timer
interrupts, per-hart invalidation, capability-backed mappings and fault
upcalls. The board guide covers the ABI, tool dependencies and trust boundary.

```sh
sh scripts/test-rv64.sh
python3 scripts/rv64.py build --harts 2
```

## Rebuild the manuscript

Install [Typst 0.15.1](https://github.com/typst/typst/releases/tag/v0.15.1) and run from the repository root:

```sh
typst compile --ignore-system-fonts nocturne-vesper-os-manuscript.typ nocturne.pdf
```

The manuscript requires no external Typst packages. The repository includes the compiled PDF and a static website; GitHub Pages serves the root of `main`. The cover image can be regenerated from page one of the PDF.

## Source preservation

The original upload is preserved without edits, SHA-256 `e4e3bbbd721504a223a7a1882a8ffd6de7a6697d95318c92cd0e42c18e496a96`. The buildable `.typ` version makes only typesetting repairs: decodes HTML-escaped heading labels, separates italic terms around slashes to avoid Typst comment delimiters, replaces unsupported `notin` spellings with the membership symbol, normalizes Markdown-style bold markers, and restores the intended abstract paragraph break. Technical prose, code listings and bibliography remain intact. Citations and technical claims are as supplied in the manuscript; they have not been independently verified here.
