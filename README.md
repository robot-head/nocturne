# Nocturne

**A Certificate-Checked Modal Framekernel in Vesper**

Architecture and formal design manuscript, December 2026. This is a research/design specification, not a claim of a released kernel or an independently verified implementation.

- **[Read the manuscript website](https://robot-head.github.io/nocturne/)**
- **[Compiled PDF](nocturne.pdf)** — 47 pages, 12 chapters, 77 reference entries
- **[Buildable Typst source](nocturne-vesper-os-manuscript.typ)**
- **[Original supplied text](nocturne_vesper_os_manuscript_typ.txt)** — byte-for-byte preserved

The manuscript spans modal ownership and hardware state, scoped regions and lexical effects, asynchronous I/O, Vesh, Astral, VesperGlass, Lumen, distributed CXL pods and certificate-backed verification. See the [Vesper language repository](https://github.com/robot-head/vesper) for the language context.

## Rebuild the manuscript

Install [Typst 0.15.1](https://github.com/typst/typst/releases/tag/v0.15.1) and run from the repository root:

```sh
typst compile --ignore-system-fonts nocturne-vesper-os-manuscript.typ nocturne.pdf
```

The manuscript requires no external Typst packages. The repository includes the compiled PDF and a static website; GitHub Pages serves the root of `main`. The cover image can be regenerated from page one of the PDF.

## Source preservation

The original upload is preserved without edits, SHA-256 `e4e3bbbd721504a223a7a1882a8ffd6de7a6697d95318c92cd0e42c18e496a96`. The buildable `.typ` version makes only typesetting repairs: decodes HTML-escaped heading labels, separates italic terms around slashes to avoid Typst comment delimiters, replaces unsupported `notin` spellings with the membership symbol, normalizes Markdown-style bold markers, and restores the intended abstract paragraph break. Technical prose, code listings and bibliography remain intact. Citations and technical claims are as supplied in the manuscript; they have not been independently verified here.
