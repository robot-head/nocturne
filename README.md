# Nocturne

**A Certificate-Checked Modal Framekernel in Vesper**

Architecture and formal design manuscript, December 2026. This is a research/design specification, not a claim of a released kernel or an independently verified implementation.

- **[Read the manuscript website](https://robot-head.github.io/nocturne/)**
- **[Compiled PDF](nocturne.pdf)** — 47 pages, 12 chapters, 77 reference entries
- **[Buildable Typst source](nocturne-vesper-os-manuscript.typ)**
- **[Original supplied text](nocturne_vesper_os_manuscript_typ.txt)** — byte-for-byte preserved

The manuscript spans modal ownership and hardware state, scoped regions and lexical effects, asynchronous I/O, Vesh, Astral, VesperGlass, Lumen, distributed CXL pods and certificate-backed verification. See the [Vesper language repository](https://github.com/robot-head/vesper) for the language context.

## Nucleus: first implementation slice

`nucleus/` is a dependency-free Vesper package implementing the bounded software custody layer described in manuscript §§1.3, 2.1–2.3, and 3.1. Its `capability_ceiling = []` omits ambient allocation and external host effects.

- Provision a validated physical extent of 1–64 4 KiB frames, with a nonzero region identity and recognized read/write/execute rights.
- Move linear frame tokens out of a fixed free bitmap, attenuate rights without escalation, return tokens only to their original pool, and refuse pool retirement with outstanding frames.
- Quarantine an existing frame in a linear pending-shootdown obligation, track each affected hart exactly once, and recover the same frame only after the pending mask is empty.

Run the reproducible positive and negative controls from the repository root using a current Vesper compiler and Python 3 (for strict lint-report validation):

```sh
VESPER=/path/to/vesper sh scripts/test-nucleus.sh
```

The script checks and lints the nucleus package and external extent consumer, requires complete warning-free lint for the joined replay, and exercises the public pure boot-extent validator in an external consumer, and concatenates the *exact* implementation with a test-only white-box replay harness in a temporary directory. It requires result 42 from the evaluator, JIT and a native executable, plus E0302 (lost frame or shootdown), E0303 (duplicate frame) and E0112 (external use of internal authority types and operations). The harness contains test-only destructors and fault injection; none are compiled into the nucleus package.

Current evidence uses the official Vesper Linux x86-64 `bootstrap-vesper-4` executable (SHA-256 `9221ead24b110205e5bc3f95bb6f670cf85be9a3c60835004060acae90adec38`). CI runs the same script on pull requests and pushes to `main` using the pinned official Linux x86-64 archive; both archive and executable SHA-256 are verified before execution. The lint gate rejects diagnostics, skipped or partial analysis, edits, suppressed/excluded diagnostics, malformed reports, and incomplete package file coverage. Intentional rejection fixtures remain separate checker tests. Canonical formatting and the checked nucleus lint passed without warnings or denies. The standalone replay avoids the pinned compiler's generic test runner limitation for linear test fixtures.

**Boundary and limits:** this is an internal software transition implementation, not an exposed capability ABI, bootable kernel, MMU, or real hardware acknowledgement driver. Boot must provide unique region identities and nonoverlapping physical ranges from its trusted memory map. An architecture adapter must actually remove mappings and authenticate request-specific hardware acknowledgements; timeout alone must never count as acknowledgement. The pinned compiler exposes fields of ordinary exported structs, so all authority types and operations are module-private, with only constants and the pure extent predicate exported. Runtime lineage is not yet ghost-erased. No Lean, Logos or RV64 refinement certificate is claimed; capability derivation trees, page-table integration, and architecture-sealed acknowledgement tokens remain future slices.

## Rebuild the manuscript

Install [Typst 0.15.1](https://github.com/typst/typst/releases/tag/v0.15.1) and run from the repository root:

```sh
typst compile --ignore-system-fonts nocturne-vesper-os-manuscript.typ nocturne.pdf
```

The manuscript requires no external Typst packages. The repository includes the compiled PDF and a static website; GitHub Pages serves the root of `main`. The cover image can be regenerated from page one of the PDF.

## Source preservation

The original upload is preserved without edits, SHA-256 `e4e3bbbd721504a223a7a1882a8ffd6de7a6697d95318c92cd0e42c18e496a96`. The buildable `.typ` version makes only typesetting repairs: decodes HTML-escaped heading labels, separates italic terms around slashes to avoid Typst comment delimiters, replaces unsupported `notin` spellings with the membership symbol, normalizes Markdown-style bold markers, and restores the intended abstract paragraph break. Technical prose, code listings and bibliography remain intact. Citations and technical claims are as supplied in the manuscript; they have not been independently verified here.
