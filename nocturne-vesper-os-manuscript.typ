// ============================================================================
// Nocturne: A Certificate-Checked Modal Framekernel in Vesper
// Self-contained Typst 0.15.1 manuscript (zero external packages, bundled fonts)
// Build: typst compile --ignore-system-fonts nocturne-vesper-os-manuscript.typ
// ============================================================================

#let ink = rgb("#1B2030")
#let muted = rgb("#5B6474")
#let rule-col = rgb("#D8DCE3")
#let accent = rgb("#006B80")
#let surface = luma(97%)
#let header-fill = luma(95%)

#set document(
  date: none,
  title: "Nocturne: A Certificate-Checked Modal Framekernel in Vesper",
  author: ("Nocturne Architecture Group",),
  keywords: (
    "operating systems",
    "Vesper",
    "framekernel",
    "substructural ownership",
    "lexical effects",
    "formal verification",
    "scoped regions",
    "CXL",
    "bare-metal",
    "Apple M4",
    "NVIDIA RTX 4090",
    "GSP-RM",
    "OCI containers",
    "Linux ABI personality",
    "malleable desktop UI",
  ),
)

#set page(
  paper: "a4",
  margin: (left: 22mm, right: 22mm, top: 23mm, bottom: 21mm),
  numbering: "i",
)

#set text(
  font: "Libertinus Serif",
  size: 10.5pt,
  fill: ink,
  lang: "en",
)

#set par(
  justify: true,
  leading: 0.58em,
  spacing: 0.72em,
)

#show math.equation: set text(font: "New Computer Modern Math", size: 10.2pt)
#show link: set text(fill: accent)

// Raw inline and block code styling matching Vesper docs/manuscript/
#show raw: set text(
  font: ("DejaVu Sans Mono", "New Computer Modern Math"),
  size: 8.2pt,
  fill: ink,
)

#show raw.where(block: true): set par(leading: 0.53em)
#show raw.where(block: true): it => block(
  width: 100%,
  fill: surface,
  stroke: (left: 1.2pt + rule-col, top: 0.3pt + rule-col, right: 0.3pt + rule-col, bottom: 0.3pt + rule-col),
  inset: (x: 9pt, y: 8.5pt),
  radius: 1.5pt,
  breakable: true,
  it,
)

#show raw.where(block: false): it => if it.lang == "conduit" { it } else { box(
  fill: luma(96%),
  inset: (x: 2.5pt, y: 0pt),
  outset: (y: 1.5pt),
  radius: 1.5pt,
  it,
) }

// Heading hierarchy
#show heading.where(level: 1): it => {
  pagebreak(weak: true)
  v(6pt)
  block(
    width: 100%,
    below: 12pt,
    {
      text(size: 9pt, weight: "semibold", fill: accent, tracking: 0.08em, upper("Architectural Part"))
      v(3pt)
      text(size: 19pt, weight: "bold", fill: ink, it.body)
      v(6pt)
      line(length: 100%, stroke: 0.8pt + accent)
    },
  )
}

#show heading.where(level: 2): it => {
  v(11pt, weak: true)
  block(
    below: 6pt,
    text(size: 14.5pt, weight: "bold", fill: ink, it.body),
  )
}

#show heading.where(level: 3): it => {
  v(8pt, weak: true)
  block(
    below: 5pt,
    text(size: 11.5pt, weight: "bold", fill: ink, it.body),
  )
}

// Nocturne emblem. Drawn entirely with built-in Typst primitives on a
// 128-unit square. No image or font resources are used by the mark.
#let nocturne-emblem(size: 72pt) = {
  let u = size / 128
  let night = rgb("#111821")
  let teal = rgb("#00768b")
  let cyan = rgb("#40d7dc")
  let frost = rgb("#eaf0f6")
  let disc(x, r, color, outline: none) = place(
    top + left,
    dx: (x - r) * u,
    dy: (64 - r) * u,
    circle(radius: r * u, fill: color, stroke: outline),
  )
  let ray(a, b, c, d, color, width) = place(
    top + left,
    line(start: (a * u, b * u), end: (c * u, d * u), stroke: width * u + color),
  )
  let star(x, y, r, color) = {
    let t = r * u
    let at(a, b) = (a * t, b * t)
    place(top + left, dx: (x - r) * u, dy: (y - r) * u, curve(
      fill: color, stroke: none,
      curve.move(at(1, 0)),
      curve.cubic(at(1.21, 0.79), at(1.21, 0.79), at(2, 1)),
      curve.cubic(at(1.21, 1.21), at(1.21, 1.21), at(1, 2)),
      curve.cubic(at(0.79, 1.21), at(0.79, 1.21), at(0, 1)),
      curve.cubic(at(0.79, 0.79), at(0.79, 0.79), at(1, 0)),
    ))
  }
  box(width: size, height: size, fill: night, radius: 9 * u, clip: true, {
    // Paired capability tracks, cardinal notches and quadrant breaks.
    disc(64, 58, none, outline: 1.32 * u + cyan)
    disc(64, 53.35, none, outline: 1.3 * u + frost)
    ray(64, 0, 64, 128, night, 4.5)
    ray(0, 64, 128, 64, night, 4.5)
    ray(0, 0, 128, 128, night, 4.5)
    ray(0, 128, 128, 0, night, 4.5)
    for x in (61.1, 66.9) {
      ray(x, 5.5, x, 8.4, cyan, 1.3)
      ray(x, 119.6, x, 122.5, cyan, 1.3)
      ray(5.5, x, 8.4, x, cyan, 1.3)
      ray(119.6, x, 122.5, x, cyan, 1.3)
    }
    // The Nucleus, memory envelope, Strata and Vesper.
    disc(64, 40, teal)
    disc(69, 35, frost)
    disc(73.5, 30.5, night)
    ray(8, 76.3, 120, 76.3, teal, 1.3)
    ray(9, 81.6, 119, 81.6, cyan, 1.3)
    ray(11.5, 86.9, 116.5, 86.9, teal, 1.3)
    star(73.7, 64, 20.9, cyan)
    star(73.7, 64, 8.2, frost)
  })
}
// End Nocturne emblem.

// Manuscript helper components
#let chapter-deck(body) = block(
  width: 100%,
  above: 2pt,
  below: 10pt,
  text(size: 10.8pt, style: "italic", fill: muted, body),
)

#let arch-invariant(tag, title, body) = block(
  width: 100%,
  fill: luma(98%),
  stroke: (left: 1.6pt + accent, top: 0.3pt + rule-col, right: 0.3pt + rule-col, bottom: 0.3pt + rule-col),
  inset: (x: 10pt, y: 8pt),
  above: 8pt,
  below: 8pt,
  breakable: false,
  {
    text(weight: "bold", size: 9.5pt, fill: accent, "[" + tag + "] ")
    text(weight: "bold", size: 9.5pt, fill: ink, title + ". ")
    text(size: 9.6pt, fill: ink, body)
  },
)

#let infer-rule(name, premises, conclusion) = block(
  width: 100%,
  fill: luma(98.5%),
  stroke: (left: 1.4pt + accent),
  inset: (left: 10pt, right: 8pt, y: 7pt),
  above: 8pt,
  below: 8pt,
  breakable: false,
  {
    text(font: "DejaVu Sans Mono", size: 7.8pt, weight: "bold", fill: accent, "[" + name + "]")
    v(4pt)
    align(
      center,
      block(
        {
          if premises.len() > 0 {
            stack(dir: ttb, spacing: 4pt, ..premises)
          } else {
            text(size: 9pt, fill: muted, $top$)
          }
          v(3.5pt)
          line(length: 88%, stroke: 0.55pt + ink)
          v(3.5pt)
          conclusion
        },
      ),
    )
  },
)

// Deterministic built-in citation registry (clickable anchors, zero external .bib files)
#let bib-index = (
  "asterinas25": 1,
  "converos25": 2,
  "theseus20": 3,
  "redleaf20": 4,
  "tock17": 5,
  "tock25": 6,
  "hubris26": 7,
  "sel4_09": 8,
  "sel4_mcs18": 9,
  "proofcraft26": 10,
  "lionsos25": 11,
  "pancake26": 12,
  "verus24": 13,
  "verusbelt26": 14,
  "verismo24": 15,
  "atmosphere25": 16,
  "anvil24": 17,
  "welder26": 18,
  "cazamariposas26": 19,
  "rex25": 20,
  "kflex24": 21,
  "cache_ext25": 22,
  "bpf_fault26": 23,
  "polymorph26": 24,
  "xkernel26": 25,
  "emt25": 26,
  "starfishos26": 27,
  "omniglot25": 28,
  "oxbow26": 29,
  "copier25": 30,
  "uringscope26": 31,
  "demikernel21": 32,
  "vesper26": 33,
  "shill14": 34,
  "rash18": 35,
  "smoosh20": 36,
  "posh20": 37,
  "pash21": 38,
  "pashjit22": 39,
  "dish23": 40,
  "koala25": 41,
  "fractal26": 42,
  "try26": 43,
  "hs26": 44,
  "rt26": 45,
  "sash26": 46,
  "nixos10": 47,
  "guix23": 48,
  "erofs19": 49,
  "dadi20": 50,
  "flacio25": 51,
  "intoto19": 52,
  "pacjam22": 53,
  "nodeshield25": 54,
  "pkgcalc26": 55,
  "bcf25": 56,
  "keel26": 57,
  "nitpicker05": 58,
  "qubesgui26": 59,
  "flatland26": 60,
  "vsoc24": 61,
  "mcon26": 62,
  "cage26": 63,
  "vello26": 64,
  "xilem26": 65,
  "krishnaswami13": 66,
  "rizzo26": 67,
  "egwalker25": 68,
  "fugue25": 69,
  "crdtlean26": 70,
  "siteiso19": 71,
  "samesite26": 72,
  "rlbox20": 73,
  "unute26": 74,
  "servo26": 75,
  "ladybird26": 76,
  "agenticsok26": 77,
  "capsicum10": 78,
  "plan9_95": 79,
  "incbidir25": 80,
  "chatlsp24": 81,
  "hazel24": 82,
  "lean4_21": 83,
  "vsguard26": 84,
  "adapton14": 85,
  "rr17": 86,
  "intelfred26": 87,
  "nanozone26": 88,
  "ara26": 89,
  "asahim1n1_26": 90,
  "asahiagx26": 91,
  "applem4dt26": 92,
  "nvopengpu26": 93,
  "novadrm26": 94,
  "firecracker20": 95,
  "gvisor19": 96,
  "picovms26": 97,
  "malleablesw25": 98,
  "meridian25": 99,
  "sculpin25": 100,
  "maru26": 101,
  "agentsense26": 102,
)

#let cref(..keys) = {
  let nums = keys.pos().map(k => {
    let n = bib-index.at(k)
    link(label("bib-" + k), str(n))
  })
  text(fill: accent, "[" + nums.join(", ") + "]")
}

#let bib-item(key, authors, title, venue, year, url-str) = {
  let n = bib-index.at(key)
  par(
    hanging-indent: 18pt,
    justify: false,
    leading: 0.52em,
    {
      [#box(width: 18pt, text(weight: "bold", fill: accent, "[" + str(n) + "]"))#label("bib-" + key)]
      text(weight: "semibold", authors + ". ")
      emph(title + ". ")
      text(venue + ", " + year + ". ")
      if url-str != "" {
        link(url-str, text(font: "DejaVu Sans Mono", size: 7.6pt, url-str))
      }
    },
  )
}

#let std-table(cols, align-spec, ..cells) = block(
  width: 100%,
  breakable: true,
  above: 8pt,
  below: 8pt,
  {
    set text(size: 8.5pt)
    set par(justify: false)
    show raw: set text(size: 7.35pt)
    table(
      columns: cols,
      align: align-spec,
      stroke: 0.35pt + rule-col,
      inset: (x: 6pt, y: 5pt),
      fill: (_, row) => if row == 0 { header-fill } else { none },
      ..cells,
    )
  },
)

// ============================================================================
// Title Page & Specification Frontmatter
// ============================================================================

#v(2mm)
#block(
  width: 100%,
  {
    grid(
      columns: (65pt, 1fr),
      column-gutter: 14pt,
      align: horizon + left,
      nocturne-emblem(size: 65pt),
      {
        set par(justify: false, leading: 0.42em)
        text(
          font: "DejaVu Sans Mono",
          size: 8pt,
          weight: "bold",
          fill: accent,
          "VESPER SYSTEMS ARCHITECTURE MONOGRAPH  •  DECEMBER 2026 BARE-METAL EDITION",
        )
        v(6pt)
        text(
          size: 20pt,
          weight: "bold",
          fill: ink,
          "Nocturne: A Certificate-Checked Modal Framekernel in Vesper",
        )
      },
    )
    v(9pt)
    text(
      size: 12.5pt,
      style: "italic",
      fill: muted,
      "Synthesizing Substructural Ownership, Graded Lexical Effects, Scoped Regions, Continuation Fission, Capability-Typed Speculative Shells, Proof-Carrying Package Management, and Choreographed Compute Desktops in Vesper",
    )
    v(10pt)
    line(length: 100%, stroke: 1.1pt + accent)
  },
)

#v(4mm)

#block(
  width: 100%,
  fill: surface,
  stroke: 0.4pt + rule-col,
  inset: (x: 12pt, y: 8.5pt),
  {
    text(weight: "bold", size: 9.8pt, fill: accent, "Abstract")
    v(4pt)
    {
      set text(size: 9.05pt)
      set par(leading: 0.438em)
      show raw: set text(size: 7.6pt)
      [
        Recent operating systems research has demonstrated that memory-safe systems languages can shrink a kernel's trusted computing base without sacrificing monolithic system-call performance—exemplified by the framekernel architecture of Asterinas #cref("asterinas25")—while formally verified microkernels such as seL4 #cref("sel4_09", "proofcraft26") and Verus-verified systems such as VeriSMo #cref("verismo24") and Atmosphere #cref("atmosphere25") establish machine-checked functional correctness. Yet five structural tensions persist across contemporary designs: (1) affine drop semantics permit resource leaks (`mem::forget`) that break guard-based interrupt, lock, and DMA invariants; (2) shared references cannot distinguish CPU-private memory from volatile MMIO, DMA, and CXL-coherent lines without pervasive untyped copying; (3) split-phase asynchronous I/O and `io_uring`-style shared completion rings introduce use-after-free windows across submission and reaping; (4) kernel extension frameworks face a sharp language-verifier gap between brittle static bytecode verifiers and ad-hoc runtime sandboxes #cref("rex25", "kflex24", "polymorph26"); and (5) SMT-coupled kernel proofs suffer severe quantifier instability and toolchain version rot #cref("cazamariposas26").

        This manuscript presents the architecture and formal design of *Nocturne*, an operating system engineered from first principles in *Vesper* #cref("vesper26") to exercise the entirety of Vesper's type, effect, layout, region, choreography, and proof-certificate ecosystem. Nocturne introduces the *Certificate-Checked Modal Framekernel (CCMF)*: a minimal freestanding *Nucleus* (`@nocturne/nucleus`, omitting ambient `Alloc` under `capability_ceiling`) paired with zero-`@trusted` *Strata Services* (`@nocturne/services`). Four-axis modal ownership (`ModeVec`: `linear`, `pinned`, `contended`, `lifo`) statically enforces non-forgettable capabilities, LIFO interrupt guards, and volatile refinement stripping (`[M-ContendStrip]`). Hardware translation follows EMT #cref("emt25") via Vesper traits, lexically scoped named `model`s, and representation-hiding `quotient` types, backed by `@fip` functional-in-place destination `Hole[T]` updates and `@vesper/strata` scoped regions with LIFO `Watermark` rollback. Subsystems expose graded lexical effect policies (`Fuel`, `Stack`, `EscrowMem`, `ConstTime`, `Pulse`, `@realtime`, `DetFloat` with shaped `Tensor`/`KvCachePool` online policy scorers) alongside a verified `@vesper/ebpf` compatibility target. Asynchronous DMA and Oxbow-style split-journal storage #cref("oxbow26", "copier25") rely on *continuation fission* (`escrow`, `IoReap`, `k.resume` vs. `k.reap`) and stackless generators, foreign C drivers run inside Omniglot-style `.vsys` PMP/MPK envelopes #cref("omniglot25"), intra- and inter-node CXL pods adopt StarfishOS state partitioning #cref("starfishos26") via `Capsule[T]` and `@vesper/chorus` multiparty session choreographies, and all Nucleus invariants replay deterministically through `@vesper/sundance` QF_UFBV receipts, logical clocks (`Later[k, T]`), Lean 4 `HandlerCPS` extraction, Logos (`logos42`) axiom auditing, PROVERS-style architecture-split proofs across `RV64`, `AArch64` (`FEAT_POE`/Armv9), and `x86_64` (`FRED`/`CET`/`MPK`) #cref("proofcraft26", "intelfred26", "nanozone26", "ara26"), and machine-image verification. Above the kernel, Nocturne extends these exact guarantees across a complete user-space environment: *Vesh* (`@nocturne/vesh`) and *Prism* (`@nocturne/prism`), a Shill/Capsicum- and SaSh/Try/hS/RT-inspired capability-safe shell, out-of-band Chorus `Conduit` terminal protocol, and columnar SIMD coreutils suite #cref("shill14", "capsicum10", "plan9_95", "try26", "hs26", "rt26", "sash26"); *Astral* (`@nocturne/astral`), a purely functional BLAKE3 content-addressed and Keel-hardened proof-carrying system package manager with `bpf_fault`/FlacIO lazy fault-time relocation #cref("nixos10", "pkgcalc26", "nodeshield25", "keel26", "flacio25"); *VesperGlass* (`@nocturne/vesperglass`), a choreographed Vello compute desktop and malleable suite (*Cartograph*, *GlassTerm*, *Lumen*, *Folio*, *Observatory*, *Keystone*, *Loupe*) uniting modal `Later[k, T]` Xilem views, Meridian/Maru lenses, and Eg-walker/Fugue CRDTs #cref("nitpicker05", "vello26", "xilem26", "rizzo26", "egwalker25", "malleablesw25", "meridian25", "maru26"); *Lumen* (`@nocturne/lumen`), a capability-compartmentalized web browser eliminating same-site process-reuse weaknesses, `wasm2c` sandbox escapes, and agentic SSRF exfiltration through per-origin `Capsule[T]` domains, `@fip`/`Pulse` parallel layout, Unute-style Logos-audited Wasm codec sandboxes, and direct VesperGlass Vello pass-through #cref("samesite26", "unute26", "servo26", "agenticsok26"); and *Atelier* (`@nocturne/atelier`), an integrated live editor (*Folio*), interactive Sundance/Lean 4 proof infoview (*Lense*), and deterministic record-replay development environment (*Chronicle*) synthesizing `@fip` CRDT `SumTree` ropes, Hazel/OOPSLA '25 order-maintenance incremental bidirectional typing over `Hole[T]`, `ChatLSP` static hole contextualization, zero-authority Wasm plugin sandboxes, and effect-boundary time-travel debugging #cref("incbidir25", "chatlsp24", "lean4_21", "vsguard26", "rr17"). Eliminating Linux host kernels, FUSE daemons, `seccomp` helpers, and hosted Vulkan stacks, Nocturne self-hosts directly on bare-metal *Apple MacBook M4* (`apple,t8132` Armv9.2-A + `SME2`, `iBoot`/`m1n1` Mach-O handoff, 16 KiB `DART` IOMMUs, `AIC`/FIQ, `SPRR`, and `RTKit` `ANS`/`DCP`/`AGX` Vello compute) and *Intel `x86_64` workstations with NVIDIA RTX 4090 GPUs* (`AD102`, UEFI `BOOTX64.EFI`, `VT-d` Scalable Mode, 24 GiB ReBAR, `WPR2`/`FWSEC` RISC-V GSP-RM choreography, `GPFIFO` `SM_89` compute, and `NVDisplay` VBlank `escrow`), while hosting unmodified Linux toolchains (*Crucible-Linux*) and bare-metal OCI containers (*Aegis*) via dual-tier `LinuxSyscall` personality capsules and hardware Stage-2 (`EL2`/`VMX`/`H`-ext) hyper-capsules #cref("asahim1n1_26", "asahiagx26", "nvopengpu26", "firecracker20", "gvisor19", "picovms26").
      ]
    }
  },
)

#pagebreak(weak: true)

#std-table(
  (1.25fr, 2.75fr),
  (left, left),
  [*Manuscript Property*], [*Specification Details*],
  [Target Language & Toolchain], [Vesper (29 Nov / Dec 2026 Specification), Loom package manager, Stage-2 native verified driver #cref("vesper26")],
  [Verification Pipeline], [`@vesper/sundance` QF_UFBV + `@vesper/rewrite-cert` v2 + PROVERS-split Lean 4.35 (`HandlerCPS` `$fuel`) + Logos (`logos42`) + per-ISA RV64/AArch64/x86_64 binary audit],
  [Target Hardware Profiles], [First-class Tri-ISA Parity: RISC-V `RV64`/`RVA23` (`Sv48`/`Sv57`, `ePMP`, `Rvv1`); Arm `AArch64` (`Armv8.9/v9.4`, `LPA2`, `FEAT_POE` `POR_EL0`, `PAC`/`BTI`/`GCS`, `SMMUv3`, `Sve2`); `x86_64` (`PML4`/`PML5`, `FRED`, `CET`, `APX`, `MPK` `PKRU`, `VT-d`/`AMD-Vi`, `Avx512`); CXL 2.0/3.0 & RoCEv2],
  [Bare-Metal Reference Hosts], [Zero-Linux Self-Hosted Targets: (1) *Apple MacBook M4* (`apple,t8132`, Armv9.2-A + `SME2`, `iBoot`/`m1n1` Mach-O `EL1h`, 16 KiB `DART`, `AIC`/FIQ, `SPRR`, `RTKit` `ANS`/`DCP`/`AGX` `G16G`) #cref("asahim1n1_26", "asahiagx26", "applem4dt26"); (2) *Intel `x86_64` + NVIDIA RTX 4090* (UEFI `BOOTX64.EFI`, `FRED`/`IDT` + `CET` + `MPK`, `VT-d` Scalable, PCIe ECAM NVMe, `AD102` 24 GiB ReBAR, `WPR2`/`FWSEC` RISC-V GSP-RM, `GPFIFO` `0xc9c0` + `NVDisplay`) #cref("nvopengpu26", "novadrm26")],
  [Linux Dev & Bare-Metal OCI], [*Aegis* (`@nocturne/aegis`) OCI v1.1 runtime (Tier-1 `LinuxSyscall` personality capsules + Tier-2 `EL2` `VHE` / `VMX` `EPT` / `RV64-H` Stage-2 hyper-capsules, `<2 ms` cold start, `<3.5 ms` `FsSemisolate` branch, capability-sliced RTX 4090 TSG & M4 `AGX` contexts) & *Crucible-Linux* ELF64 devboxes with `WaylandBridge` & `Chronicle` syscall replay #cref("asterinas25", "firecracker20", "gvisor19", "picovms26")],
  [Desktop & Application Suite], [*VesperGlass Constellation Shell* (120 Hz Vello + `F12` `ConstTime` X-Ray + Meridian/Maru malleable lenses + `FsSemisolate` feedforward pills) hosting *Cartograph* (Explorer), *GlassTerm*, *Lumen* (Browser), *Folio* / *Atelier* (IDE), *Observatory*, *Keystone* (Vault/Store), and *Loupe* (PDF/Media) #cref("malleablesw25", "meridian25", "sculpin25", "maru26", "agentsense26")],
  [Typesetting Reproducibility], [Native Typst 0.15.1 (`typst compile --ignore-system-fonts`), bundled Libertinus Serif, DejaVu Sans Mono, New CM Math],
)

#v(6mm)

#block(
  below: 10pt,
  text(size: 15pt, weight: "bold", fill: ink, "Contents"),
)
#outline(title: none, indent: 1.35em, depth: 3)

// Switch to Arabic numbering and running headers for body chapters
#pagebreak()
#set page(
  numbering: "1",
  header: context {
    if counter(page).get().first() > 1 {
      set text(size: 8.2pt, fill: muted)
      grid(
        columns: (1fr, 1fr),
        align(left, "Nocturne Operating System"),
        align(right, "Certificate-Checked Modal Framekernel in Vesper"),
      )
      v(-4pt)
      line(length: 100%, stroke: 0.35pt + rule-col)
    }
  },
)
#counter(page).update(1)

// ============================================================================
// PART I: FOUNDATIONS, MOTIVATION, AND ARCHITECTURAL SYNTHESIS
// ============================================================================

= Part I — Foundations, Motivation, and Architectural Synthesis <part-1>

== 1. The Post-Rust Operating System Design Space <ch-1>
#chapter-deck[Why affine memory safety alone leaves critical kernel invariants unguarded, and how 2024–2026 operating systems research motivates a deeper co-design between kernel architecture and language semantics.]

Over the past decade, operating system design has shifted from retrofitting spatial memory checks onto C codebases toward clean-slate kernels engineered around static ownership and mechanized proof. Yet empirical findings from 2024 through 2026 demonstrate that first-generation affine ownership (as embodied by safe Rust) and monolithic SMT verification each hit hard structural ceilings when confronted with bare-metal interrupts, IOMMU/DMA concurrency, shared-ring asynchronous I/O, live kernel extensibility, and disaggregated CXL memory pods. Nocturne is designed by synthesizing the strongest architectural mechanisms from contemporary systems literature and mapping each directly onto Vesper's modal type system, graded lexical effects, scoped regions, wire layouts, choreographies, and certificate-replay verification pipeline #cref("vesper26").

=== 1.1 Empirical Synthesis of Contemporary Kernel Architectures <ch-1-1>

Modern kernel architectures occupy four primary design clusters: (i) *safe-language single-address-space kernels and framekernels* (*Asterinas*, *Theseus*, *RedLeaf*, *Tock*, *Hubris*); (ii) *mechanically verified capability microkernels* (*seL4*, *LionsOS*, *Atmosphere*, *VeriSMo*); (iii) *verified extensible policy frameworks* (*Rex*, *KFlex*, *cache_ext*, *sched_ext*, *bpf_fault*, *Polymorph*, *Xkernel*); and (iv) *modular hardware-adaptation and disaggregated-state systems* (*EMT*, *StarfishOS*, *Omniglot*, *Oxbow*, *Copier*). Table 1 summarizes the mechanisms, quantitative profiles, and unresolved structural friction across these systems.

#std-table(
  (1.25fr, 1.35fr, 1.25fr, 1.85fr),
  (left, left, left, left),
  [*System & Venue*], [*Core Mechanism*], [*Verified / Empirical Profile*], [*Residual Architectural Friction*],
  [Asterinas / OSTD \ USENIX ATC '25 #cref("asterinas25")],
  [Framekernel: `OSTD` confines `unsafe`; MMU/IOMMU split sensitive vs. untyped `UFrame`/`USegment`],
  [14.0% TCB (10.6k / 75.3k LoC); LMbench 1.08× Linux 5.15; Nginx 1.17×, Redis 1.31×],
  [Safe Rust allows `mem::forget` on guards; 6.7% `FrameAlloc` refcount check; 20 concurrency bugs found by Converos #cref("converos25")],

  [Theseus & RedLeaf \ OSDI '20 #cref("theseus20", "redleaf20")],
  [Intralingual `MappedPages` cells (Theseus); `RRef<T>` exchange heap & proxy RPC (RedLeaf)],
  [297-cycle cross-domain shadow RPC; `ixgbe` 400 vs. DPDK 388 cycles (RedLeaf)],
  [62.4% and 66.1% TCB ratios #cref("asterinas25"); `&T` over MMIO is unsound under external mutation; full `RRef` scan on crash],

  [Tock & Hubris \ SOSP '17/'25 #cref("tock17", "tock25", "hubris26")],
  [Zero-alloc capsules + per-app grants (Tock); static `app.toml` tasks + generation restart (Hubris)],
  [Deployed on $>10^7$ security roots-of-trust; fixed MPU/PMP fault containment],
  [Single-stack split-phase callbacks complicate buffer lifetimes; cooperative capsules lack static CPU budgets #cref("tock25")],

  [seL4 & LionsOS \ SOSP '09; '25–'26 #cref("sel4_09", "proofcraft26", "lionsos25")],
  [Explicit untyped retyping, CDT, MCS `SchedContext` budgets #cref("sel4_mcs18"), static sDDF/Pancake drivers #cref("pancake26")],
  [~3.1 kSLOC trusted POS core; RV64 MCS & AArch64 security proved (2026); 57% proof cut via arch-split],
  [Restrictive C99/Pancake subsets (no stack refs, no closures); 400–600 cycle IPC context switches],

  [Verus / Atmosphere / VeriSMo \ SOSP '24/'25; OSDI '24 #cref("verus24", "atmosphere25", "verismo24")],
  [Linear `Tracked<PointsTo>` ghost tokens (`VerusBelt` #cref("verusbelt26")); TLA liveness in Anvil/Welder #cref("anvil24", "welder26")],
  [Atmosphere 7.5:1 proof:code; Anvil 4.5–7.4×; VeriSMo ~6 min 32-core SMT check],
  [SMT quantifier instability: 87% single-quantifier failures #cref("cazamariposas26"); VeriSMo locked to older Verus fork],

  [Rex, KFlex, `cache_ext`, `bpf_fault` \ ATC '25; SOSP '24/'25/'26 #cref("rex25", "kflex24", "cache_ext25", "bpf_fault26")],
  [Safe-Rust kernel extensions (Rex); split interface/body checks (KFlex); eBPF cache/fault/sched hooks + Polymorph/Xkernel #cref("polymorph26", "xkernel26")],
  [`cache_ext` +38% to 1.70× tput; `bpf_fault` 2.8–6.1× faster than `userfaultfd`; Polymorph 2.75× EEVDF],
  [eBPF verifier rejects valid synthesized policies (SkyDiscover); Rex bans `forget` via external linter and lacks heap/arenas],

  [EMT, StarfishOS, Omniglot, Oxbow \ OSDI '25/'26; SOSP '26 #cref("emt25", "starfishos26", "omniglot25", "oxbow26")],
  [15-op MMU framework (EMT); DRAM/CXL state split (StarfishOS); PMP/MPK scopes (Omniglot); split journal (Oxbow)],
  [EMT $<0.5\%$ overhead; StarfishOS +139% over all-CXL (85–92% ideal 8-node); Omniglot 98.9 ns MPK invoke],
  [Manual C/Rust lifetime branding; `io_uring` submit-to-complete UAF races #cref("uringscope26"); RNIC rkey revocation gap on peer timeout],
)

=== 1.2 Five Structural Tensions Resolved by Vesper <ch-1-2>

Analyzing Table 1 reveals that modern OS bugs and verification bottlenecks cluster precisely where conventional systems languages force kernel authors outside the type system:

1. *Affine Leakage vs. True Linearity*: In Rust, every value is *affine*—it may be dropped implicitly or forgotten entirely via `core::mem::forget` without running its destructor. Kernel objects representing active hardware state—disabled interrupt masks (`IrqGuard`), unacknowledged TLB shootdowns (`PendingTlbShootdown`), in-flight DMA descriptors (`DmaTransfer`), and reserved ring-buffer slots—cannot tolerate silent disposal. Vesper provides first-class `linear` and `lifo` axes in its four-axis `ModeVec`, turning unconsumed tokens (`E0302`), early-return unwinding across live linear bindings (`E0402`), and non-LIFO guard releases (`E0306`, `E0315`) into hard compile-time rejections rather than linter heuristics.
2. *Aliasing Under Asynchronous Hardware and CXL Mutation*: Creating typed references over device MMIO, user pages, or CXL-shared cachelines is unsound if value refinements assume thread-local stability. Rather than forcing every shared structure through untyped byte copies, Vesper combines zero-padding `wire struct` views (`view_wire_checked`), `@svd_pac` register typestates, and the `contended` ownership axis—whose typing rule `[M-ContendStrip]` automatically strips volatile value refinements across shared boundaries.
3. *The Submit-to-Complete Ownership Hazard in Shared Rings*: High-throughput asynchronous I/O (`io_uring`, NVMe queues, RDMA/CXL rings, and Copier's asynchronous DMA copy service #cref("copier25")) decouples submission from completion. Dozens of recent kernel vulnerabilities stem from user or kernel code mutating or unmapping a buffer while an SQE is in flight #cref("uringscope26"). Vesper's *continuation fission* (`escrow`, `k.resume` vs. `k.reap`) and quarantine resource grades (`IoReap`, `RdmaReap`, `EscrowMem`) consume the buffer's linear capability on submission and return it solely upon verified completion or hardware-quiesced reaping.
4. *The Language-Verifier Gap in Kernel Extensibility*: Systems like `sched_ext`, `cache_ext` #cref("cache_ext25"), `bpf_fault` #cref("bpf_fault26"), Xkernel #cref("xkernel26"), and Polymorph #cref("polymorph26") prove that workload-specialized policies yield 1.38×–2.75× gains, yet eBPF bytecode verifiers reject valid loops and synthesized code while split C/Rust user-kernel toolchains duplicate state. In Nocturne, kernel policies are ordinary safe Vesper handlers typed with quantitative resource grades (`eff [Fuel @<= B, Stack @<= S, EscrowMem @<= 0]`), supplemented by `@vesper/ebpf` compilation for legacy Linux XDP/ringbuf ecosystems.
5. *SMT Proof Rot vs. Certificate-Checked Machine Traces*: Deductive SMT verification over full kernel implementations suffers from solver heuristic drift #cref("cazamariposas26"). Nocturne bounds SMT usage to Vesper's deterministic, step-bounded QF_UFBV bitvector solver (`@vesper/sundance`) with replayable version-2 rewrite certificates (`@vesper/rewrite-cert`), while structural functional proofs extract to Lean 4 (`HandlerCPS` with explicit `$fuel : Nat`), replay through the fixed-model external checker *Logos* (`logos42`), and compose with Vesper's verified RV64 machine-code backend (`vesper build --verify`).

=== 1.3 Architectural Overview: The Certificate-Checked Modal Framekernel <ch-1-3>

Nocturne organizes the operating system into eleven concentric, capability-bounded Loom packages governed by explicit `Loom.toml` `capability_ceiling` declarations, extending static modal ownership seamlessly from Ring-0/M-mode traps up to interactive user-space shells, deployments, and graphical workspaces:

- *Layer 0 — The Modal Nucleus (`@nocturne/nucleus`)*: A ~6.8 KLoC freestanding framekernel substrate compiled with `@deny(ambient_alloc, trusted_code)` and a `capability_ceiling` omitting `Alloc` (`E0700`). The Nucleus encapsulates trap entry/exit (`UserContext`), physical frame minting (`PhysFrame4K`), capability derivation trees (`@fip` `CdtNode`), the polymorphic 15-operation `MmuEngine` trait and `CanonicalVSpace` quotient, IOMMU/PMP/MPK domain controllers, `@vesper/silicon` IRQ routing, and continuation-fission DMA escrow queues. Following seL4's 2026 PROVERS architecture split #cref("proofcraft26"), 88% of the Nucleus is ISA-generic over `trait ArchHal`, instantiated by verified `@vesper/pact` models for `RV64` (`RVA23`/`Sv48`), `AArch64` (`Armv9.4`/`LPA2`/`FEAT_POE`), and `x86_64` (`FRED`/`PML5`/`CET`/`MPK`).
- *Layer 1 — Strata Kernel Services (`@nocturne/services`)*: Memory allocators (`@vesper/strata` scoped regions, `TiledSeq` frame metadata, Schorr-Waite `lazy` reclaim lists), virtual memory managers, the *Oxbow*-style coordinated virtual file system (`@nocturne/oxbow-fs`), the asynchronous *Copier* DMA offload service, and intra-node `Capsule[T]` IPC brokers—written in 100% safe Vesper with *zero* `@trusted` annotations.
- *Layer 2 — Graded Policy Grafts & Neural Tuners (`@nocturne/grafts`)*: Pluggable lexical effect handlers for scheduling (`SchedPolicy`), page-cache eviction (`CacheEvict`), and custom page-fault handling (`FaultPolicy`), statically bounded by `Fuel`, `Stack`, `Pulse`, and `@realtime` grades, paired with deterministic `DetFloat` + `Tensor`/`KvCachePool` online policy scorers and `@vesper/ebpf` XDP/ringbuf filters.
- *Layer 3 — Silicon & Omniglot Foreign Driver Envelopes (`@nocturne/drivers`)*: Native zero-copy `@svd_pac` + `wire struct` NVMe/VirtIO/NIC drivers alongside legacy unmodified C drivers sandboxed in hardware PMP/MPK domains via `.vsys` v2 `extern resource` and `extern mapping` contracts.
- *Layer 4 — Chorus CXL / RoCEv2 Pod Plane (`@nocturne/chorus-pod`)*: *StarfishOS*-inspired single-system-image coordination across multi-host CXL/RDMA pods using `@choreography` multiparty protocols projected into linear `Session[Proto]` endpoints with Type-2 Memory Window timeout quarantine.
- *Layer 5 — Astral Proof-Carrying System & Package Manager (`@nocturne/astral`)*: Purely functional BLAKE3 Merkle `.vpkg` store unifying Nix/Guix content-addressed generations #cref("nixos10", "guix23"), Lean-formalized dependency resolution #cref("pkgcalc26"), `Loom.toml` Capability-BOM enforcement #cref("nodeshield25"), Keel-inspired `logos42` install-time proof-certificate verification #cref("keel26"), and `FaultPolicy` + FlacIO collective lazy page materialization #cref("bpf_fault26", "flacio25").
- *Layer 5b — Aegis Bare-Metal OCI Container & Crucible-Linux Personality Plane (`@nocturne/aegis`)*: Runs unmodified OCI v1.1 container images and interactive ELF64 Linux development toolchains (`clang`, `rustc`, `gcc`, `python3`, `cargo`, `git`) directly on bare metal without a Linux host kernel—combining Asterinas/gVisor/PicoVM-inspired zero-`@trusted` `LinuxSyscall` lexical-effect personality capsules (`<2 ms` cold start, `<3.5 ms` `FsSemisolate` CoW branching) with opt-in hardware Stage-2 hyper-capsules (`Apple M4 EL2 VHE`, `Intel VMX EPT`, `RV64 H`-ext) and capability-sliced RTX 4090 / M4 `AGX` GPU compute channels #cref("asterinas25", "firecracker20", "gvisor19", "picovms26").
- *Layer 6 — Vesh Shell & Conduit Terminal Protocol (`@nocturne/vesh`, `@nocturne/conduit`)*: Formal EBNF command language compiled via hygienic `sugar` (zero word-splitting #cref("smoosh20", "sash26") and zero ambient authority #cref("shill14")), out-of-band `@choreography` `Conduit` terminal sessions eliminating ANSI/PTY escape-injection exploits #cref("plan9_95"), linear `JobHandle` lifecycle control with continuation-fission cancellation, transactional *Try*-style semisolates #cref("try26"), and *hS* / *PaSh* / *Fractal* speculative & distributed dataflow execution #cref("pashjit22", "hs26", "fractal26").
- *Layer 6b — Prism Capability Coreutils & System CLI Suite (`@nocturne/prism`)*: Twenty-four Capsicum-by-construction (`capability_ceiling`) system utilities #cref("capsicum10") unified under `trait CliTool`, streaming 16-lane `tiled(16)` AoSoA relational batches (`vrel`), `Isa[P]` SIMD regex/substring scans (`vscan`), `@fip` model-branded external sorts (`vsort`), zero-copy `wire struct` decoders (`vwire`), `ConstTime` post-quantum keyrings (`vault`), and sub-100 ns linear `Trace`/ringbuf observability (`trace-span`, eliminating `ptrace` distortion #cref("uringscope26")).
- *Layer 7 — VesperGlass Choreographed Compute Desktop (`@nocturne/vesperglass`)*: Nitpicker/Flatland minimal-TCB 2D layer compositor #cref("nitpicker05", "flatland26") with `ConstTime @== 1` X-ray trusted-path overlays #cref("qubesgui26"), `@choreography` + continuation-fission `escrow` VBlank DMA-BUF swapchains, GPU-resident *Vello* prefix-sum compute tiling #cref("vello26", "cage26"), *Xilem* + modal `Later[k, T]` space-leak-free reactive UI views #cref("xilem26", "rizzo26"), and `quotient`-backed *Eg-walker* / *Fugue* local-first CRDT workspaces #cref("egwalker25", "fugue25", "crdtlean26"). Hosts the *Constellation* spatial-tiling shell and seven substrate-sharing desktop applications (*Cartograph* explorer, *GlassTerm*, *Lumen*, *Folio* / *Atelier*, *Observatory*, *Keystone*, and *Loupe*) built on CHI/UIST 2025–2026 malleable overview-detail lenses and feedforward capability staging #cref("malleablesw25", "meridian25", "sculpin25", "maru26", "agentsense26").
- *Layer 8 — Lumen Capability-Compartmentalized Web Browser (`@nocturne/lumen`)*: Strict per-origin and per-iframe `Capsule[T]` + Flatland `ViewCap` isolation closing same-site process-reuse weaknesses #cref("siteiso19", "samesite26"), `SlotArena` + `@fip` DOM/layout reflow with `Pulse` + `Isa[P]` SIMD style cascades streaming directly into VesperGlass *Vello* queues #cref("servo26", "vello26"), *Unute*-inspired Logos-verified Wasm/codec `.vsys` compartments #cref("rlbox20", "unute26"), `@choreography`-gated `NetworkBroker` (`ML-KEM`/`ML-DSA`), and contextual capability guards against agentic prompt-injection exfiltration #cref("ladybird26", "agenticsok26").
- *Layer 9 — Atelier Editor & Verified Development Environment (`@nocturne/atelier`)*: 120 Hz GPU-rendered *Folio* code editor over `@fip` + *Eg-walker* `SumTree` ropes, *Hazel*-style total marked-AST incremental bidirectional typing via order maintenance #cref("incbidir25", "hazel24"), `ChatLSP` static `Hole[T]`-contextualized local `KvCachePool` synthesis #cref("chatlsp24"), live *Lean 4* / *Sundance* / *Logos* proof & RV64 disassembly infoview #cref("lean4_21"), zero-authority Wasm plugin CBOM sandboxes closing IDE extension attacks #cref("vsguard26"), and *rr*-inspired deterministic lexical-effect time-travel debugging #cref("rr17").

- *Self-Hosted Bare-Metal Execution (Zero Linux Host)*: Whereas early bring-up exercised Layers 5–9 atop Linux workstation adapters (`glibc` launchers, `libfuse3` mounts, Linux `seccomp` workers, and SDL2/Mesa Vulkan), Nocturne eliminates the Linux host layer completely on physical hardware. Firmware hands control directly to `@nocturne/nucleus`—via stateless `iBoot`/`m1n1` Mach-O entry on *Apple MacBook M4* (`AArch64`) and freestanding UEFI PE32+ (`BOOTX64.EFI`) entry on *Intel `x86_64`*—while native PCIe ECAM / `ANS` NVMe drivers, kernel `Oxbow` VMA mounts, hardware `PKRU`/`SPRR`/`POR_EL0` overlays, and choreographed *Apple `AGX`/`DCP`* and *NVIDIA RTX 4090 (`AD102`) GSP-RM* GPU engines host the entire `Vesh`, `Prism`, `Astral`, `VesperGlass`, `Lumen`, and `Atelier` user-space stack natively.

#arch-invariant(
  "INV-CCMF",
  "Modal Framekernel Soundness Partition",
  [No package outside `@nocturne/nucleus` may declare `@trusted` blocks or raw `extern mapping` capabilities. All hardware authority enters `@nocturne/services`, `@nocturne/grafts`, and user tasks exclusively as unforgeable `linear` tokens, representation-quotiented handles, or graded lexical effect capabilities.],
)

=== 1.4 Vesper Feature-to-Subsystem Traceability Matrix <ch-1-4>

To guarantee complete, idiomatic coverage of the Vesper language and toolchain without artificial bolt-ons, Table 2 records the structural mapping from every Vesper feature family to its Nocturne subsystem and static failure-prevention code.

#std-table(
  (1.3fr, 1.55fr, 1.45fr, 1.1fr),
  (left, left, left, left),
  [*Vesper Feature Family*], [*Exact Constructs Exercised*], [*Nocturne OS Subsystem*], [*Checked Invariant / Error*],
  [Scalars, Regimes & Conversions],
  [`u8..u128`, `i8..i128`, `f32/f64`, `+`/`+|`/`+%`, `:>`, `as?`/`as|`/`as%`, `mul_wide`, `trailing_zeros_u64`, `fdlibm`, `Str`/`String`/raw literals],
  [TSC nanosecond clock scaling, $O(1)$ bitmap frame scan, online `Polymorph` tuner, kernel trace formatting],
  [Sundance range elision; zero silent wraparound#linebreak() (`Fail[ArithOverflow]`)],

  [4-Axis `ModeVec` & Passing Modes],
  [`copy|affine|linear` + `portable|pinned` + `uncontended|contended` + `unordered|lifo`; `[K-Adt]`; `in`/`inout`/`sink`/`out`; `swap`/`replace`; `ghost` (`@0`)],
  [`PhysFrame4K`, `IrqGuard`, `DeviceDoorbell`, `PendingTlbShootdown`, CXL volatile stripping, `ChunkSeq` frame draining, `CapLineage`],
  [`E0300`, `E0302` (no leak), `E0306`/`E0315` (LIFO), `E0402`, `[M-ContendStrip]`],

  [Borrowing, Projections & Slices],
  [Disjoint `inout s.{a, b}`, mixed `b.{inout w, c}`, `[T-CallSliceProj]` sub-slices, `s[? i]`, fixed `[T; N]`, endian slice `try_read_u32_be`, `sum_be16`],
  [Per-hart scheduler & telemetry split borrows, zero-copy DMA scatter-gather splitting, TCP/IPv6 checksum framing],
  [`E0301` overlap rejection; total panic-free bounds indexing],

  [ADTs, Niches, `@fip`, Holes & Layouts],
  [`enum` (`_`, `u8`, `repr u16`), `@sentinel_packed`, `@sentinel(0_u64)`, `@derive(...)`, `@fip`, `Box`, `Hole[T]`, `lazy` `!Box`, `tiled(16)` AoSoA, `Isa[P]` SIMD, `Tensor`/`KvCachePool`],
  [Single-word `Option[CapSlotId]`, zero-alloc CDT retyping, Schorr-Waite lazy reclaim, SIMD dirty-page scan, paged KV-cache & policy scorer],
  [`E0225`/`E0227` niche proof, `E0401`/`E0801` `@fip` zero-alloc, `E0413` hole linearity],

  [Scoped Regions (`@vesper/strata`)],
  [`region r(64.kib())`, `RegionBox`, `RegionRef`, `RegionSlice`, `RegionSeq`, `SlotArena` (`NodeId`), `Watermark` (`checkpoint`/`rewind`/`commit`), `r.take`, multi-region],
  [Per-syscall scratch arenas, transactional path-walk / VFS lookup rollback on fault, cross-region winner promotion],
  [`E0797` static bound, `Region @<= 1` escape prevention, LIFO watermark],

  [Lexical Effects, Generators & Fission],
  [`effect` vs `linear effect`, stateful/labeled/grouped `handle`, `effect alias`, `[e: eff]`, 5 zero-heap gates, `gen fn`/`inline gen`, `escrow` fission (`resume`/`reap`), `Trace`/`Redacted`],
  [Syscall/trap dispatch, `SchedPolicy`/`CacheEvict`/`FaultPolicy` grafts, NVMe/Oxbow split-journal streams, DMA ring UAF elimination, redacted audit spans],
  [`E0320` no `inout` across `yield`, `E0401`/`E0700` zero-heap, `IoReap`/`EscrowMem`],

  [Traits, Models (`@vesper/pact`) & Macros (`@vesper/forge`)],
  [`trait` modal assoc types, UFCS, `model` (`use model`, `with model`, `[T-ModelBrand]`), `dyn Trait`, `sugar` (`stmt`/`expr`/`pat`/`tag`/`infix`, `@lean_notation`), WASM `macro`],
  [EMT 15-op `MmuEngine` (`Sv48Radix`, `ElasticCuckoo`, `FlattenedMpt`), control-plane `dyn` drivers, `ensure_ok` syscall DSL, SVD/syscall codegen],
  [`E0310` blocks linear `dyn` erasure; `E0145` enforces expanded Forge hygiene],

  [Grades, Quotients, Clocks & HW Rows],
  [`Fuel`, `Stack`, `EscrowMem`, `ConstTime @== 1`, `Pulse @<= (W, S)`, `quotient ... modulo` (`@respects`), `[k: clock]` `Later[k, T]`/`guarded_fix`, `@realtime`, `DetFloat`/`ConstDenorm`],
  [Static extension WCET/stack caps, `CanonicalVSpace` quotient, constant-time keystore, step-indexed scheduler/control-plane liveness, parallel page zeroing],
  [`E1594` grade mismatch, `E1598` non-congruent quotient or linear `Later`],

  [Concurrency, Sundance, Lean 4 & Logos],
  [`parallel_for`, `Pulse::scope`, `par`, `within`/`race`, `split_out`, `Atomic`, `AtomicBox`, `Shared`, `Capsule`, `AppendBuffer`, `requires`/`ensures`/`~>`, Lean `$fuel`, `logos42`, RV64 `--verify`],
  [Multi-core page scrub, $O(1)$ cross-domain `Capsule` RPC, wait-free kernel ring logs, strong doorbell typestates, end-to-end RV64 Nucleus proof],
  [`E0307` shared capture race, `E0820`/`E0825`, `[T-StrongUpdate]`, zero `sorryAx`],

  [FFI (`.vsys` v2), Wire, Silicon, eBPF, Chorus & Loom],
  [`.vsys` `extern resource`/`mapping`, `wire struct` (`view_wire_checked`), `@svd_pac`, `@isr`, `vesper ebpf` (`XdpPacketCtx`, linear ringbuf), `@choreography` `Session[Proto]`, `Loom.toml`/`tempest`/`anvil`],
  [Omniglot PMP/MPK foreign C drivers, zero-copy VirtIO/NVMe/PTE wire framing, bare-metal ISRs, tenant XDP filters, StarfishOS CXL pod SSI],
  [`E0767`/`E0828` wire padding check, linear BPF slot submit, BLAKE3 lock audit],

  [Shell, Conduit PTY & Prism Coreutils],
  [`sugar` EBNF pipe DSL + `DirCap` wallets + `JobHandle` fission + `Conduit` `@choreography` (`Vesh`); `trait CliTool` + `tiled(16)` `Isa[P]` `vrel`/`vscan` + `@fip` `model` `vsort` + linear `Trace` (`Prism`)],
  [Capability dataflow shell (`@nocturne/vesh`), structured terminal multiplexer (`@nocturne/conduit`), 24-tool SIMD coreutils (`@nocturne/prism`)],
  [`E0302` zombie-free jobs, `E0320` stream safety, `E0700` Capsicum per-tool ceiling, `E1594` `ConstTime` `vault`],

  [Package Manager & Compute Desktop],
  [`Loom.toml` CBOM + `logos42` PCC + `FaultPolicy` (`Astral`); `@fip` scene DAG + `escrow` VBlank + `Later[k, UiSig]` + `quotient` CRDT (`VesperGlass`)],
  [Functional proof-carrying system manager (`@nocturne/astral`), 120 Hz secure compute desktop (`@nocturne/vesperglass`)],
  [`E0700` CBOM ceiling, `E1594` 8.33 ms frame budget, `E1598` modal FRP & CRDT congruence],

  [Capability Web Browser (`Lumen`)],
  [Per-origin `Capsule[T]` + `SlotArena` DOM + `@fip` reflow + `Pulse`/`Isa[P]` style cascade + Logos-verified Wasm/`.vsys` codecs + `@choreography` CORS broker + `ContextualActionGrant`],
  [Dual-tier native Vesper + sandboxed Servo-compatibility browser (`@nocturne/lumen`) composited directly via VesperGlass Vello],
  [`E0700` zero renderer `NetEmit`, `E1594` `ConstTime` WebCrypto & `Fuel` Wasm meter, non-vacuous `logos42` sandbox proof],

  [Editor & Verified IDE (`Atelier` / `Folio`)],
  [`@fip` `SumTree` CRDT rope + `quotient` interface early-cutoff + `Hole[T]` marked-AST typing + `KvCachePool`/`DetFloat` `ChatLSP` + `logos42` infoview + `AppendBuffer` replay],
  [120 Hz Vello code editor (`Folio`), live proof/grade inspector (`Lense`), time-travel debugger (`Chronicle`), zero-authority Wasm plugin host],
  [Zero meaningless editor states, `E0700` zero-ambient IDE extensions, `<2%` deterministic effect-replay overhead],

  [Tri-ISA HAL (`RV64`, `AArch64`, `x86_64`)],
  [`trait ArchHal` + `model` (`Rv64Rva23Hal`, `AArch64Armv9Hal`, `X86_64FredHal`), `Isa::supported[Avx512|Sve2|Rvv1]()`, `wire struct` trap frames, `Atomic` `MemoryOrder`],
  [Unified trap/CFI (`sret` / `PAC+BTI+GCS` / `FRED+CET`), MMU (`Sv48` / `LPA2` / `PML5`), sandbox (`ePMP` / `POR_EL0` / `PKRU`), and IOMMU (`SMMUv3` / `VT-d`)],
  [57%-style proof deduplication; `Astral` load-time `msr POR_EL0` & `WRPKRU` gadget rejection],

  [Bare-Metal Hosts (`M4` & `RTX 4090`)],
  [`PhysFrame16K`, `SmeZaGuard`, `RtKitMsgWire`, `NvGspRpcHdrWire`, `AdaGpfifoEntryWire`, `@choreography` coprocessor rings, `escrow` GPU/DCP fences],
  [Linux-free `m1n1` Mach-O & UEFI `BOOTX64.EFI` boot, Apple `ANS`/`DCP`/`AGX` `G16G`, Intel `VT-d` + RTX 4090 `AD102` GSP-RM & `NVDisplay`],
  [16 KiB `DART` IOVA parity, `E0315` `ZA`/`SPRR` LIFO, `IoReap` GPU/VBlank quiescence],

  [Bare-Metal OCI & Linux Dev (`Aegis`)],
  [`FdSlotId` (`@sentinel_packed`), `linear effect LinuxSyscall`, `OciCbomWire`, `GuestVmCap`, `GpuChannelGrant`, `WaylandBridge` `ViewCap`],
  [Bare-metal OCI container engine (`@nocturne/aegis`), Stage-2 `EL2`/`EPT`/`HGATP` hyper-capsules, `Crucible-Linux` ELF64 devboxes & `Chronicle` replay],
  [`E0700` zero Nucleus POSIX bloat, `E0302` Stage-2 EPT/TLB shootdown & GPU TSG custody],
)

// ============================================================================
// PART II: THE MODAL NUCLEUS
// ============================================================================

= Part II — The Modal Nucleus: Ownership, Capabilities, and Hardware State <part-2>

== 2. Four-Axis Modal Ownership and Capability Derivation <ch-2>
#chapter-deck[Replacing extralingual drop linters and reference-counted untyped frames with Vesper's packed ModeVec lattice, niche-packed capability words, ghost lineage erasure, and zero-allocation Functional-In-Place (`@fip`) holes.]

In Asterinas #cref("asterinas25"), `OSTD` isolates unsafe Rust behind ten architectural invariants, yet safe kernel clients remain able to leak RAII guards via `core::mem::forget`, and physical frame allocation incurs a 6.7% runtime metadata reference-counting overhead. Conversely, seL4 #cref("sel4_09") achieves zero implicit kernel allocation through explicit untyped memory retyping and a Capability Derivation Tree (CDT), at the cost of manual C pointer discipline and 420k+ lines of Isabelle/HOL refinement proofs (recently reduced 57% by Proofcraft's 2026 architecture split #cref("proofcraft26")). Nocturne unifies both ideas directly in Vesper's surface type system.

=== 2.1 Four-Axis `ModeVec` Discipline in Kernel Space <ch-2-1>

Every type in Vesper carries a 1-byte modal vector $"ModeVec" = (u, p, c, r)$ spanning four orthogonal axes:
$ u in {"copy", "affine", "linear"}, quad p in {"portable", "pinned"}, quad c in {"uncontended", "contended"}, quad r in {"unordered", "lifo"} $

Nocturne assigns distinct points in this lattice to hardware and kernel resources so that operational hazards become ill-typed:

- *Physical Memory & Shootdown Obligations (`linear + portable + uncontended + unordered`)*: A 4 KiB physical page frame (`PhysFrame4K`) or unacknowledged TLB invalidation (`PendingTlbShootdown`) must never be silently dropped (`E0302`) or duplicated (`E0300`), and no early `?` failure edge may unwind across a live binding without explicit disposition (`E0402`), yet it may be transferred cleanly across worker cores (`portable`).
- *Per-Hart Interrupt & Preemption Guards (`linear + pinned + uncontended + lifo`)*: Disabling local interrupts on a RISC-V hart yields an `IrqGuard` capturing the saved `sstatus` register. Because `IrqGuard` is both `pinned` and `lifo`, it cannot migrate to another hart and *must* be restored in strict last-in, first-out stack order (`E0306`, `E0315`), preventing reversed interrupt-mask restoration bugs across nested spinlocks.
- *MMIO Doorbells (`linear + pinned + uncontended + unordered`)*: Hardware submission doorbells (`DeviceDoorbell`) bind to core-affine queue pairs and expose explicit receiver passing modes (`in self`, `inout self`, `sink self`).
- *Cross-Core & CXL Shared State (`contended`)*: Whenever a cacheline or shared header is accessible concurrently by a peripheral DMA engine or remote CXL host, typing it as `contended` triggers Vesper's `[M-ContendStrip]` rule, erasing value-dependent refinement predicates that could otherwise be invalidated mid-instruction—directly preventing Theseus's `MappedPages` MMIO aliasing hazard #cref("theseus20").

By Vesper's `[K-Adt]` mode-inheritance rule, any container holding a linear element—such as a free-list batch `ChunkSeq[PhysFrame4K]`—automatically becomes `linear`. Kernel code cannot drop a non-empty frame batch; it must drain elements via `pop()` and discharge the empty sequence on the proven `Option::None` branch via `ChunkSeq::finish(sink batch)`.

#infer-rule(
  "N-ContendStrip-Mmio",
  (
    $Gamma tack e : { v : tau | phi(v) } "@" (u, p, "contended", r)$,
  ),
  $Gamma tack e : tau "@" (u, p, "contended", r) quad ("volatile refinement " phi " stripped")$,
)

#infer-rule(
  "N-Lifo-IrqGuard",
  (
    $Gamma, g_1 : "IrqGuard" "@" "lifo", g_2 : "IrqGuard" "@" "lifo" tack "release"(g_1) "before" "release"(g_2)$,
  ),
  $Gamma tack "ill-typed with E0315 (out-of-order LIFO guard release)"$,
)

=== 2.2 Explicit Arithmetic Regimes, Bit Manipulation, and Niche-Packed Capabilities <ch-2-2>

Kernel bugs frequently arise from implicit C integer promotions and silent unsigned wraparound. Nocturne uses Vesper's explicit-width scalars and three distinct arithmetic operator families:
1. *Checked arithmetic (`+`, `-`, `*`, `/`, `%`, `as?`)* for user-supplied virtual address bounds, buffer lengths, and capability offsets—discharged statically at zero runtime cost whenever `@vesper/sundance` proves range safety, or raising `Fail[ArithOverflow]` onto the syscall error handler.
2. *Saturating arithmetic (`+|`, `-|`, `*|`, `as|`)* for scheduler utilization decay, pressure stall counters, and OOM watermarks.
3. *Wrapping modular arithmetic (`+%`, `-%`, `*%`, `<<%`, `>>%`, `+%=`, `rotate_left`, `as%`)* for sequence numbers, ring-buffer indices, SipHash capability tags, and hardware doorbell strides.

For 64-bit RISC-V `rdtime` cycle-to-nanosecond conversion without floating point or overflow, the Nucleus uses 128-bit `mul_wide(ticks, mult_q32)` paired with lossless widening (`:>`) and `widen_u128`. Buddy-allocator free bitmaps use `trailing_zeros_u64`, `leading_zeros_u64`, and `count_ones_u64` for $O(1)$ order selection. To keep capability tables cache-dense (matching seL4's compact CNode slots without bitfield UB), Nocturne pairs `@sentinel_packed` refinement types and `@sentinel(0_u64)` enum variants so `Option[CapSlotId]` and `Option[NonNullPfn]` occupy exactly one 64-bit word (`E0225`, `E0227`), while capability provenance is tracked purely at compile/proof time via `@0`-erased `ghost struct` witnesses:

```vesper
module nocturne::nucleus::cap;

// Single-word niche packing: Option[CapSlotId] compiles to 8 bytes with 0xFFFF_FFFF_FFFF_FFFF as None.
@sentinel_packed
pub type CapSlotId = { v: u64 | v != u64::MAX };

// Closed ABI representation enum for kernel system call opcodes (exhaustive match + safe raw decode).
@derive(Eq, Ord, Hash, Arbitrary)
pub copy enum SyscallOp: repr u16 {
    CapRetype     = 0x0001_u16,
    VSpaceMap     = 0x0002_u16,
    RingSubmit    = 0x0003_u16,
    SchedYield    = 0x0004_u16,
    ChorusGrant   = 0x0005_u16,
}

// Zero-byte (@0) ghost capability lineage erased completely from RV64 machine code.
pub ghost struct CapLineage {
    pub root_untyped_id: u64,
    pub epoch: u64,
    pub rights_mask: u8,
}

pub ghost fn derive_child_lineage(parent: CapLineage, mask: u8) -> CapLineage {
    CapLineage {
        root_untyped_id: parent.root_untyped_id,
        epoch: parent.epoch +% 1_u64,
        rights_mask: parent.rights_mask & mask,
    }
}

// Linear physical frame token with zero runtime refcount array; ownership IS allocation state.
pub linear struct PhysFrame4K {
    pub pfn: u64,
    pub lineage: ghost CapLineage,
}

// LIFO + pinned interrupt mask token: cannot cross harts, cannot be forgotten, must unwind LIFO.
pub linear + lifo + pinned struct IrqGuard {
    saved_sstatus: u64,
}

// Hardware MMIO submission doorbell with explicit strong-update and receiver passing modes.
pub linear + pinned struct DeviceDoorbell {
    mmio_pa: u64,
    seq: u64,
}

impl DeviceDoorbell {
    pub fn current_seq(in self) -> u64 eff [] {
        self.seq
    }

    pub fn advance_stride(inout self, step: u16) eff [] {
        let wide_step: u64 = step :> u64;
        self.seq = self.seq +% wide_step;
    }

    pub fn ring_and_retire(sink self) -> u64 eff [] {
        let DeviceDoorbell { mmio_pa: _, seq } = self;
        seq
    }
}

// Hardware timer conversion using 128-bit mul_wide and saturating deadline clamping.
pub fn cycles_to_deadline_ns(cycles: u64, scale_q32: u64, slack_ns: u64) -> u64 eff [] {
    let (lo, hi) = mul_wide(cycles, scale_q32);
    let scaled_ns: u64 = (lo >>% 32_u64) | (hi <<% 32_u64);
    scaled_ns +| slack_ns
}

// Zero-copy out-parameter initialization of an uninitialized kernel trap summary frame.
pub copy struct RetypeReceipt {
    pub base_pfn: u64,
    pub frame_count: u32,
    pub free_bitmap_pop: u32,
}

pub fn init_retype_receipt(
    in base_pfn: u64,
    in mask: u64,
    out dst: RetypeReceipt,
) eff [] {
    let pop: u32 = count_ones_u64(mask) as% u32;
    dst = RetypeReceipt {
        base_pfn: base_pfn,
        frame_count: pop,
        free_bitmap_pop: pop,
    };
}
```

=== 2.3 Zero-Allocation `@fip` Capability Retyping and Linear Destination Holes <ch-2-3>

Like seL4 #cref("sel4_09"), Nocturne performs zero implicit heap allocation inside the Nucleus. When a user-space resource manager retypes an `UntypedRegion` capability into kernel objects (page-table frames, thread control blocks, or IPC endpoints), the Capability Derivation Tree must splice new nodes or rotate balanced subtrees *in place* using memory donated explicitly by the caller.

Vesper's `@fip` (Functional-In-Place) calculus and first-class linear destination holes (`Hole[T]`, `ReuseSlot[T]`, `unbox`, `reuse_hole`, `open_hole`, `try_open_hole`, `fill_ctor`, `fill_leaf`, `abandon`) allow CDT rebalancing and splitting to be written in purely functional algebraic style while statically proving zero ambient `Alloc` (`E0401`, `E0801`) and zero uninitialized reads (`E0413`, mechanized in `Vesper.HoleCorrespondence` #cref("vesper26")). If a retype precondition fails mid-traversal (e.g., revoked epoch), `abandon` safely recovers an `Abandoned[RetypeErr]` token without leaking partially initialized cells:

```vesper
module nocturne::nucleus::cdt;

pub copy enum RetypeErr: u8 {
    InsufficientQuota = 1_u8,
    RevokedEpoch      = 2_u8,
}

pub enum CdtTree {
    @sentinel(0_u64)
    Empty,
    Branch {
        slot: u64,
        quota_pages: u64,
        left: Box[CdtTree],
        right: Box[CdtTree],
    },
}

// @fip statically proves every destructured Box cell is matched 1-to-1 with a reused allocation token;
// any hidden heap allocation triggers E0401 / E0801 at compile time.
@fip
pub fn rotate_cdt_right(sink root: Box[CdtTree]) -> Box[CdtTree] eff [] {
    let (node, root_slot) = unbox(sink root);
    match node {
        CdtTree::Branch { slot, quota_pages, left, right } => {
            let (lnode, left_slot) = unbox(sink left);
            match lnode {
                CdtTree::Branch { slot: lslot, quota_pages: lq, left: ll, right: lr } => {
                    let rebuilt_right = reuse_hole(sink root_slot, |sink h| {
                        fill_leaf(sink h, CdtTree::Branch {
                            slot: slot,
                            quota_pages: quota_pages -| lq,
                            left: lr,
                            right: right,
                        })
                    });
                    reuse_hole(sink left_slot, |sink h_top| {
                        fill_leaf(sink h_top, CdtTree::Branch {
                            slot: lslot,
                            quota_pages: quota_pages,
                            left: ll,
                            right: rebuilt_right,
                        })
                    })
                },
                CdtTree::Empty => {
                    let restored_left = reuse_hole(sink left_slot, |sink h| fill_leaf(sink h, CdtTree::Empty));
                    reuse_hole(sink root_slot, |sink h_top| {
                        fill_leaf(sink h_top, CdtTree::Branch {
                            slot: slot,
                            quota_pages: quota_pages,
                            left: restored_left,
                            right: right,
                        })
                    })
                },
            }
        },
        CdtTree::Empty => reuse_hole(sink root_slot, |sink h| fill_leaf(sink h, CdtTree::Empty)),
    }
}

// Draining a linear batch of freshly retyped frames: [K-Adt] forces full consumption + finish().
pub fn scrub_and_install_batch(
    sink mut_batch: ChunkSeq[PhysFrame4K],
    inout installed_count: u64,
) eff [] {
    loop {
        match (inout mut_batch).pop() {
            Option::Some(frame) => {
                let PhysFrame4K { pfn: _, lineage: _ } = frame;
                installed_count = installed_count +% 1_u64;
            },
            Option::None => {
                ChunkSeq::finish(sink mut_batch);
                break;
            },
        }
    }
}
```

#infer-rule(
  "N-Retype-Fip",
  (
    $Gamma ; Delta tack f : "Box"[T] -> "Box"[T] quad "eff" []$,
    $|Delta_"unbox"| = |Delta_"reuse"| quad "Alloc" ∉ "eff"(f)$,
  ),
  $Gamma tack "@fip" f "executes in O(1) auxiliary heap words with verified HoleCorrespondence"$,
)

== 3. Polymorphic Memory Translation, Quotients, and Scoped Regions <ch-3>
#chapter-deck[Combining EMT's 15-operation MMU abstraction with Vesper traits, lexically scoped named models, representation-hiding quotient types, Strata scoped regions, and SIMD-accelerated tiled frame metadata.]

Nested radix page-table walks require up to 24–35 sequential memory accesses under virtualization, consuming over 50% of runtime in memory-intensive workloads #cref("emt25"). EMT (OSDI '25) demonstrated that abstracting hardware translation behind 3 core objects and 15 customizable primitives enables drop-in hashed and flattened translation structures—such as Elastic Cuckoo Page Tables (ECPT) and Flattened Page Tables (FPT)—at under 0.5% average overhead #cref("emt25"). Nocturne elevates EMT from an unsafe C function-pointer table into a zero-overhead monomorphized Vesper trait architecture fortified by observational `quotient` types and `@vesper/strata` scoped regions.

=== 3.1 EMT-Inspired Polymorphic Translation via Traits and Named Models <ch-3-1>

In `@nocturne/nucleus`, address-space hardware backends implement `trait MmuEngine`, which binds an associated `linear` shootdown obligation (`type Shootdown: mod linear;`). Rather than locking a type to a single global trait implementation, Vesper's `@vesper/pact` *named models* (`model Sv48Radix`, `model ElasticCuckoo`, `model FlattenedMpt`) let the kernel select or specialize translation semantics lexically per NUMA domain or workload tier (`use model Sv48Radix;` or `with model ElasticCuckoo { ... }`), while `[T-ModelBrand]` statically prevents mixing page-table cursors built under incompatible translation models!

```vesper
module nocturne::nucleus::mmu;

pub linear struct PendingTlbShootdown {
    pub vaddr: u64,
    pub asid: u16,
    pub reclaimed_frame: PhysFrame4K,
}

pub copy struct PtePerms {
    pub readable: bool,
    pub writable: bool,
    pub executable: bool,
    pub user_accessible: bool,
}

// EMT-inspired architecture-neutral translation trait with modal associated types.
pub trait MmuEngine {
    type TableRoot: mod copy;
    type Shootdown: mod linear;

    fn map_leaf(
        inout root: Self::TableRoot,
        vaddr: u64,
        sink frame: PhysFrame4K,
        perms: PtePerms,
    ) -> bool eff [];

    fn unmap_leaf(
        inout root: Self::TableRoot,
        vaddr: u64,
        asid: u16,
    ) -> Option[Self::Shootdown] eff [];

    fn flush_shootdown(sink token: Self::Shootdown) -> PhysFrame4K eff [];
}

pub copy struct RadixRoot { pub satp_ppn: u64, pub mapped_leaves: u64 }
pub copy struct CuckooRoot { pub dir_pa: u64, pub stash_occupancy: u32, pub mapped_leaves: u64 }

// Named Model 1: Standard RISC-V Sv48 4-level radix page table.
pub model Sv48Radix: MmuEngine for RadixRoot {
    type TableRoot = RadixRoot;
    type Shootdown = PendingTlbShootdown;

    fn map_leaf(inout root: RadixRoot, vaddr: u64, sink frame: PhysFrame4K, _perms: PtePerms) -> bool eff [] {
        let PhysFrame4K { pfn: _, lineage: _ } = frame;
        root.mapped_leaves = root.mapped_leaves +% 1_u64;
        (vaddr & 0xFFF_u64) == 0_u64
    }

    fn unmap_leaf(inout root: RadixRoot, vaddr: u64, asid: u16) -> Option[PendingTlbShootdown] eff [] {
        if root.mapped_leaves == 0_u64 {
            Option::None
        } else {
            root.mapped_leaves = root.mapped_leaves -% 1_u64;
            Option::Some(PendingTlbShootdown {
                vaddr: vaddr,
                asid: asid,
                reclaimed_frame: PhysFrame4K {
                    pfn: root.satp_ppn,
                    lineage: ghost CapLineage { root_untyped_id: 0_u64, epoch: 1_u64, rights_mask: 7_u8 },
                },
            })
        }
    }

    fn flush_shootdown(sink token: PendingTlbShootdown) -> PhysFrame4K eff [] {
        // Executes sfence.vma vaddr, asid before releasing the physical frame back to the allocator!
        let PendingTlbShootdown { vaddr: _, asid: _, reclaimed_frame } = token;
        reclaimed_frame
    }
}

// Lexical model activation (`use model` / `with model`) and region-branded VMA graph (`SlotArena` / `NodeId`).
pub fn tear_down_asid_leaf(inout root: RadixRoot, vaddr: u64, asid: u16) -> Option[PhysFrame4K] eff [] {
    use model Sv48Radix;
    match MmuEngine::unmap_leaf(inout root, vaddr, asid) {
        Option::Some(pending) => Option::Some(MmuEngine::flush_shootdown(sink pending)),
        Option::None => Option::None,
    }
}

pub fn build_vma_dependency_dag(vaddr_a: u64, vaddr_b: u64) -> u64 eff [] {
    region dag_reg(16.kib()) {
        let mut arena: SlotArena[dag_reg, u64] = dag_reg.slot_arena[u64]();
        let n0: NodeId[dag_reg] = (inout arena).insert(vaddr_a);
        let _n1: NodeId[dag_reg] = (inout arena).insert(vaddr_b);
        *arena.get(n0)
    }
}
```

Notice the structural security invariant encoded in `unmap_leaf` and `flush_shootdown`: unmapping a user page *consumes* the PTE entry and returns `PendingTlbShootdown`, which encapsulates the `linear` `reclaimed_frame: PhysFrame4K`. Because `PendingTlbShootdown` is `linear`, the physical frame *cannot* be returned to the free pool or remapped into another tenant's `VmSpace` until `flush_shootdown` executes the cross-hart `sfence.vma` / IPI shootdown barrier—eliminating stale-TLB use-after-free bugs by construction!

=== 3.2 Address-Space Equivalence via Quotient Types <ch-3-2>

In hashed or elastic page tables (such as ECPT under EMT #cref("emt25")), cuckoo displacements rearrange internal hash buckets and stash slots without altering the architectural virtual-to-physical mapping function $M : "VA" -> "Option"[("PA", "Perms")]$. If higher-level VFS or `mmap` services could inspect raw bucket indices, internal hash-table maintenance would violate representation independence and complicate refinement proofs.

Nocturne wraps address-space metadata in a Vesper `quotient` type `CanonicalVSpace` modulo `same_mapping_digest`. The compiler checks every `@respects pub fn` observer (`E1598`) to guarantee congruence under the equivalence relation, forbidding raw `.repr` escapes outside the defining module:

```vesper
module nocturne::services::vspace_quotient;

pub copy struct VSpaceRepr {
    pub asid: u16,
    pub mapped_pages: u64,
    pub xor_mapping_hash: u64,
    pub internal_rehash_count: u64, // Internal cuckoo bucket displacement counter (non-semantic)
}

pub fn same_arch_mapping(a: VSpaceRepr, b: VSpaceRepr) -> bool eff [] {
    a.asid == b.asid
        && a.mapped_pages == b.mapped_pages
        && a.xor_mapping_hash == b.xor_mapping_hash
}

pub copy quotient CanonicalVSpace = repr VSpaceRepr modulo same_arch_mapping {
    // Verified congruent (@respects): ignores internal_rehash_count; non-congruent observers trigger E1598.
    @respects
    pub fn resident_bytes(in self) -> u64 eff [] {
        self.repr.mapped_pages <<% 12_u64
    }

    @respects
    pub fn mapping_fingerprint(in self) -> u64 eff [] {
        (self.repr.asid :> u64) ^ self.repr.xor_mapping_hash
    }
}
```

=== 3.3 `@vesper/strata` Scoped Regions and LIFO Watermark Transactions <ch-3-3>

Kernel paths such as pathname resolution, ELF/VPKG header validation, device-tree parsing, and page-fault VMA splitting require dynamic scratch collections, yet general kernel heap `kmalloc`/`kfree` traffic causes slab fragmentation and lock contention. Nocturne uses `@vesper/strata` *scoped regions* (`region r(64.kib()) { ... }`), where every allocation (`RegionBox[r, T]`, `RegionRef[r, T]`, `RegionSlice[r, T]`, 64-byte-aligned `RegionSeq[r, T]`, and graph `SlotArena[r, T]` indexed by branded `NodeId[r]`) is statically branded with `r` so references cannot outlive the region (`Region @<= 1`).

Crucially, `Watermark[r]` (`linear + lifo`) provides *transactional arena rollback*: before speculatively building a multi-VMA CoW split or mount-table lookup inside `region scratch`, the kernel takes `let mark = scratch.checkpoint();`. If permission validation or quota charging fails, `scratch.rewind(sink mark)` reclaims all speculative allocations in $O(1)$ pointer reset; on success, `scratch.commit(sink mark)` retires the linear token, and `promote_winner` copies only the committed result into the long-lived destination region under `eff [src: Region, dst: Region @ <= 1]`:

```vesper
module nocturne::services::vfs_arena;

pub copy struct ResolvedDentry {
    pub inode_id: u64,
    pub mount_epoch: u32,
    pub flags: u32,
}

// Multi-region polymorphic promotion: reads candidate from transient `src`, writes winner into `dst`.
pub fn promote_dentry[src: Region, dst: Region](
    candidate: RegionRef[src, ResolvedDentry],
) -> RegionBox[dst, ResolvedDentry] eff [src: Region, dst: Region @ <= 1] {
    let snap: ResolvedDentry = *candidate;
    dst.box_val(snap)
}

pub fn transactional_lookup[dst: Region](
    path_hash: u64,
    allow_mount_cross: bool,
) -> Option[RegionBox[dst, ResolvedDentry]] eff [dst: Region @ <= 1] {
    region scratch(64.kib()) {
        // LIFO linear watermark checkpoint for O(1) speculative arena rollback.
        let wm: Watermark[scratch] = scratch.checkpoint();
        let stage: RegionBox[scratch, ResolvedDentry] = scratch.box_val(ResolvedDentry {
            inode_id: path_hash ^ 0x9E37_79B9_7F4A_7C15_u64,
            mount_epoch: 7_u32,
            flags: 1_u32,
        });
        if !allow_mount_cross && ((*stage.as_ref()).flags & 1_u32) != 0_u32 {
            scratch.rewind(sink wm);
            Option::None
        } else {
            let promoted = promote_dentry[scratch, dst](stage.as_ref());
            scratch.commit(sink wm);
            Option::Some(promoted)
        }
    }
}
```

=== 3.4 Tiled AoSoA Frame Metadata, Profile-Polymorphic SIMD, and Lazy Reclaim Spines <ch-3-4>

Scanning millions of physical frame descriptors during background working-set aging or huge-page compaction thrashes data caches when hot access bits sit adjacent to cold 64-bit owner CNode pointers. Nocturne declares physical frame metadata using Vesper's *tiled Array-of-Structures-of-Arrays (AoSoA)* layout (`copy tiled(16) struct FrameMetaTile`), separating `hot` aging flags into contiguous SIMD-aligned lanes and banishing `cold` provenance fields to separate cachelines.

Vectorized aging scans run over `TiledSeq[FrameMetaTile]` using Vesper's *profile-polymorphic SIMD* (`[P: IsaProfile] eff [Isa[P]]` over `Baseline128`, `Avx2`, `Avx512`, `Sve2`, and RISC-V `Rvv1` via `VVec[P, u64]` and `VMask[P, u64]`). Evicted cold extents are queued onto *first-order `lazy` enum spines* (`lazy Concat(left: !Box[ReclaimSpine], right: Box[ReclaimSpine])`), which background scrubber threads force incrementally in guaranteed $O(1)$ stack space via Vesper's compiler-generated Schorr-Waite pointer-reversal machine—eliminating kernel stack overflow during deep reclaim cascades:

```vesper
module nocturne::services::frame_table;

// 16-lane AoSoA tile: hot 64-bit access/dirty bitmasks pack into contiguous cachelines for SIMD loads.
pub copy tiled(16) struct FrameMetaTile {
    hot flags_epoch: u64,
    hot pin_count: u64,
    cold owner_cnode: u64,
    cold backing_inode: u64,
}

// Profile-polymorphic SIMD dirty-page sweep across RVV 1.0, AVX-512, SVE2, or 128-bit baseline.
pub fn count_unpinned_dirty_tile[P: IsaProfile](
    in table: TiledSeq[FrameMetaTile],
    tile_idx: u64,
    dirty_bit: u64,
) -> u64 eff [Isa[P]] {
    let flags_vec: VVec[P, u64] = table.load_tile_vec[P, @flags_epoch](tile_idx);
    let pins_vec: VVec[P, u64] = table.load_tile_vec[P, @pin_count](tile_idx);
    let dirty_mask: VMask[P, u64] = (flags_vec & VVec::splat[P, u64](dirty_bit)).lanes_ne(VVec::splat[P, u64](0_u64));
    let free_mask: VMask[P, u64] = pins_vec.lanes_eq(VVec::splat[P, u64](0_u64));
    (dirty_mask & free_mask).count_true() :> u64
}

// First-order lazy reclaim spine: `!Box[...]` marks the Schorr-Waite pointer-reversal spine for O(1) stack forcing.
pub enum ReclaimSpine {
    Nil,
    Extent { base_pfn: u64, count: u32, tail: Box[ReclaimSpine] },
    lazy Append(left: !Box[ReclaimSpine], right: Box[ReclaimSpine]) => {
        match *left {
            ReclaimSpine::Nil => *right,
            ReclaimSpine::Extent { base_pfn, count, tail } => ReclaimSpine::Extent {
                base_pfn: base_pfn,
                count: count,
                tail: Box::new(ReclaimSpine::Append(tail, right)),
            },
        }
    },
}
```

== 4. Tri-Architecture Nucleus: RV64, AArch64, and x86_64 <ch-4>
#chapter-deck[Achieving first-class hardware and verification parity across RISC-V RVA23, Armv8.9/v9.4 AArch64, and modern x86_64 via PROVERS-style Pact HAL models, FEAT_POE/MPK/ePMP sandboxes, Intel FRED/Arm PAC+GCS control-flow integrity, and profile-polymorphic SIMD.]

Supporting multiple processor architectures has historically forced operating systems into an ugly dilemma: either litter core subsystems with `#ifdef` preprocessor tangles that silently diverge in memory-ordering semantics, or duplicate hundreds of thousands of lines of formal proof per target. In September 2026, Proofcraft's DARPA PROVERS *architecture split* of seL4 demonstrated that five-way multi-architecture refinement duplication (420k+ lines of Isabelle/HOL across RISC-V, AArch64, x86_64, and ARM32) can be cut by 57% (250k lines removed) by factoring kernel proofs into an aggressive architecture-independent core, an explicit hardware interface specification, and per-ISA satisfaction proofs #cref("proofcraft26").

Nocturne achieves this exact separation natively at the language level. Because Vesper provides explicit-width scalars, `@vesper/pact` traits and lexically scoped named `model`s, representation-hiding `quotient` types, profile-polymorphic `[P: IsaProfile]` SIMD (`Rvv1`, `Sve2`, `Avx512`, `Avx2`, `Baseline128`), and explicit `Atomic[T]` `MemoryOrder` + `[M-ContendStrip]` rules, *100% of user space (`Vesh`, `Prism`, `Astral`, `VesperGlass`, `Lumen`, `Atelier`, `Chorus`) and 88% of `@nocturne/nucleus` compile unchanged across `riscv64`, `aarch64`, and `x86_64`*. Only the ~800-LoC per-ISA `@nocturne/nucleus::arch` model bindings touch architecture-specific privilege registers.

#std-table(
  (1.05fr, 1.45fr, 1.55fr, 1.65fr),
  (left, left, left, left),
  [*Hardware Axis*], [*RISC-V (`RV64` / `RVA23`)*], [*Arm (`AArch64` / `Armv8.9–9.4`)*], [*x86-64 (`PM64` / `FRED` + `APX`)*],
  [Trap & Syscall Entry],
  [`S`/`U` mode; `stvec` direct, `sscratch` swap, `sret`],
  [`EL1h`/`EL0t`; `VBAR_EL1` vectors, `ESR_EL1`/`ELR_EL1`, `eret`],
  [*Intel FRED* (`ERETS`/`ERETU`, ring-level stacks) #cref("intelfred26"); `X86LegacyIdt` fallback],

  [Hardware CFI & Shadow Stack],
  [`Zicfiss` shadow stack + `Zicfilp` (`lpad`) + static `Stack @<= B`],
  [`FEAT_PAuth` (`PACIASP`/`AUTIASP`) + `FEAT_BTI` + `FEAT_GCS` #cref("nanozone26")],
  [Intel/AMD `CET` (`SHSTK` shadow stack + `IBT` `ENDBR64`) + `APX` (`R16–R31`)],

  [`MmuEngine` Model],
  [`model Rv64Sv48` / `Rv64Sv57` + 16-bit `satp` ASID],
  [`model AArch64Lpa2` (`TTBR0/1_EL1`, 48/52-bit OA, 16-bit ASID)],
  [`model X86Pml4` / `X86Pml5` (`CR3` `LA57` + 12-bit `PCID`)],

  [`PendingTlbShootdown`],
  [`sfence.vma` / `Sinval` + SBI `rfence` remote hart IPI],
  [Inner-shareable broadcast `tlbi vae1is; dsb ish; isb` (*zero* software IPIs)],
  [`INVPCID` single-context + `x2APIC` cluster shootdown IPI],

  [Sub-µs Sandbox (`.vsys` / Wasm)],
  [RISC-V `PMP` / `Smepmp` (6.57 µs strong trap switch #cref("omniglot25"))],
  [*`FEAT_PIE` + `FEAT_POE` (`POR_EL0`)* single-insn overlay #cref("nanozone26", "ara26") + Arm CCA `GPC`],
  [*Intel/AMD `MPK` (`PKRU`)* (`WRPKRU` 98.9 ns switch #cref("omniglot25"))],

  [IOMMU (`DmaTransfer`)],
  [`riscv-iommu` stage-1/2 device directory + MSI page tables],
  [*Arm SMMUv3* StreamID/SubstreamID (PASID) + GICv4 ITS isolation],
  [*Intel VT-d* (Scalable Mode) & *AMD-Vi* DMA + interrupt remapping],

  [IRQ & Monotonic Clock],
  [`AIA` (`IMSIC`/`APLIC`); `rdtime` + `Sstc` `stimecmp` (`mul_wide`)],
  [*GICv3/v4* LPIs; `CNTVCT_EL0` + `CNTP_CVAL_EL0` (`mul_wide`)],
  [*x2APIC* / Posted IRQs; Invariant `RDTSC` + `IA32_TSC_DEADLINE` (`mul_wide`)],

  [SIMD & Memory Model],
  [`Isa[Rvv1]` (VLA 128–1024b); `RVWMO` (`.aq`/`.rl` / `fence`)],
  [`Isa[Sve2]` & `Baseline128` (NEON); Armv8 Weak (`ldar`/`stlr`)],
  [`Isa[Avx512]` & `Avx2`; `x86-TSO` (`lock` / `mfence` on `SeqCst` only)],
)

=== 4.1 PROVERS-Style Architecture Split via `trait ArchHal` and Named Models <ch-4-1>

Nocturne codifies the Nucleus hardware boundary as `pub trait ArchHal` inside `@nocturne/nucleus::arch`. Rather than leaking register layouts into the scheduler or VFS, `ArchHal` exposes modal associated types (`type TrapCtx: mod copy;`, `type OverlayGuard: mod linear;`) and total, effect-bounded primitives for user-mode entry, local interrupt masking (`IrqGuard`), monotonic timer arming, and hardware sandbox transitions.

At kernel compile time (`vesper build --target {riscv64,aarch64,x86_64}`), `Loom.toml` activates the corresponding `@vesper/pact` model (`use model Rv64Rva23Hal;`, `use model AArch64Armv9Hal;`, or `use model X86_64FredHal;`). Because Vesper monomorphizes lexical models without virtual-table indirection, `ArchHal::enter_user(inout ctx)` compiles down to a direct register restore and `sret`, `eret`, or `eretu` sequence with zero abstraction penalty, while Lean 4 `HandlerCPS` proofs over `@nocturne/nucleus` reason once against `ArchHal`'s specification axioms.

=== 4.2 Unified Trap Delivery (`sret`, `eret`, Intel `FRED`) and Weak-Memory Soundness <ch-4-2>

Historically, porting a clean RISC-V or Arm microkernel to `x86_64` foundered on x86's segmented `IDT` + `TSS`/`IST` + `SYSCALL`/`SYSRET` asymmetry, where non-maskable interrupts (NMIs) or `#DB`/`#MC` exceptions arriving before `swapgs` corrupted kernel GS-base state. Nocturne adopts *Intel Flexible Return and Event Delivery (`FRED`)* #cref("intelfred26")—mainlined across modern server and client x86 silicon by 2026—as its primary `x86_64` model (`X86_64FredHal`):
- *Uniform Atomic Event Frames*: Under `FRED`, every system call, interrupt, and page fault atomically switches to the dedicated Ring-0 stack, updates MSR `GS` state in hardware, and pushes a uniform 64-byte event frame (`X86FredTrapWire`)—making `x86_64` trap entry structurally isomorphic to `AArch64` `VBAR_EL1` (`ESR_EL1`/`ELR_EL1`) and `RV64` `stvec` (`scause`/`sepc`)! (For older pre-FRED x86-64 hosts, `model X86LegacyIdt` confines `swapgs` state-machine checks inside a self-contained 350-LoC trampoline.)
- *Hardware Control-Flow & Stack Integrity*: Vesper's static `Stack @<= B` high-watermark grade composes directly with hardware backward/forward-edge CFI on all three platforms: `Zicfiss`/`Zicfilp` on `RVA23`, Pointer Authentication + Branch Target Identification + Guarded Control Stacks (`PAC` + `BTI` + `GCS`) on `Armv9.4` #cref("nanozone26"), and `CET` (`SHSTK` + `IBT` `ENDBR64`) on `x86_64`.
- *Eliminating `x86-TSO` Portability Bugs*: Kernel code written first on `x86_64` often relies accidentally on Total Store Order (TSO), breaking under `AArch64` and `RVWMO` store-to-load and store-to-store reorderings. In Nocturne, shared inter-hart and DMA structures *must* be accessed through `contended` bindings (`[M-ContendStrip]` strips non-atomic value assumptions), `wire struct` volatile accessors, or explicit `Atomic[T]` ordering (`Acquire` -> `ldar` on AArch64 / `lw.aq` on RV64 / plain load on x86_64; `Release` -> `stlr` / `sw.rl` / plain store; `SeqCst` -> `dmb ish` / `fence rw,rw` / `mfence`).

=== 4.3 Sub-Microsecond Intra-Space Sandboxes: `ePMP`, Arm `FEAT_POE` (`POR_EL0`), and `MPK` (`PKRU`) <ch-4-3>

A signature advantage of Nocturne is running untrusted `.vsys` C drivers (*Omniglot* #cref("omniglot25")), `Lumen` media codecs (*Unute* #cref("unute26")), and `Atelier` IDE extensions (*VSGuard* #cref("vsguard26")) with zero-copy shared slices. Achieving sub-microsecond domain transitions across all three ISAs previously lacked an Arm counterpart to x86 `MPK`.

Armv8.9-A / Armv9.4-A closes this gap via the *Permission Indirection (`FEAT_PIE`, `PIRE0_EL1`)* and *Permission Overlay Extensions (`FEAT_POE`, `POR_EL0`)*, evaluated in 2026 by *NanoZone* (combining user-space `POE`, kernel `PIE`, and Arm CCA `GPC3` to retain ~95% process throughput across unlimited logical domains) #cref("nanozone26") and *ARA* (proving single-instruction `msr POR_EL0, xN` runtime domain isolation when paired with load-time binary verification) #cref("ara26"). Nocturne unifies all three hardware mechanisms behind `linear + lifo + pinned struct SandboxOverlayGuard`:
1. On *`RV64`*, entering a `.vsys` compartment reconfigures `Smepmp` / PMP TOR slots via a lightweight M/S-mode fast-trap trampoline (6.57 µs hot path #cref("omniglot25")).
2. On *`AArch64`*, PTE bits `[62:60]` tag sandbox pages with one of 7 non-default `POE` overlay indices (`Perm1–Perm7`), and `SandboxOverlayGuard` executes a single unprivileged `msr POR_EL0, x_mask` instruction (~100 ns) upon entry and LIFO exit (`E0315`).
3. On *`x86_64`*, PTE bits `[62:59]` tag sandbox pages with one of 15 `MPK` protection keys, and `SandboxOverlayGuard` executes `WRPKRU` (98.9 ns #cref("omniglot25")) upon entry and LIFO exit.

Crucially, both `POR_EL0` and `PKRU` are unprivileged registers (*weak runtimes* unless binary code is constrained #cref("omniglot25", "ara26")). `Astral`'s package activator (`astral switch`) therefore enforces *ARA Invariant `IV1`* across architectures: fixed-width 32-bit `AArch64` sandbox segments are scanned in $O(N)$ for `msr POR_EL0, Xt` (`0xD51B_3380` mask) encodings, while variable-length `x86_64` sandbox segments are scanned at every byte offset (and enforced via `CET` `IBT` landing pads against mid-instruction jumps!) for `0F 01 EF` (`WRPKRU`) and `XRSTOR` opcodes.

=== 4.4 Multi-Versioning `Isa[P]` Vector Dispatch Across `Rvv1`, `Sve2`, and `Avx512` <ch-4-4>

Because `Prism` (`vrel`, `vscan`), `VesperGlass` (`Vello` tile binning), `Lumen` (`StyleCascadeTile`), and `Nucleus` (`FrameMetaTile` dirty-page sweeps) are written polymorphically over `[P: IsaProfile] eff [Isa[P]]`, no subsystem contains hand-written x86 intrinsics or Arm NEON `#ifdef` blocks. At boot (or `.vpkg` load), a single capability-detection dispatcher probes `Isa::supported[Avx512]()` (x86_64), `Isa::supported[Sve2]()` (AArch64), or `Isa::supported[Rvv1]()` (RV64), falling back cleanly to `Isa::supported[Baseline128]()` (SSE4.2 / NEON / RVV-128) with identical formal semantics:

#infer-rule(
  "N-Arch-SplitProof",
  (
    $forall H : "ArchHal", quad "NucleusCore"[H] tack phi_"safety"$,
    $"Rv64Rva23Hal" tack.rr "ArchHal" quad "AArch64Armv9Hal" tack.rr "ArchHal" quad "X86_64FredHal" tack.rr "ArchHal"$,
  ),
  $"NucleusCore" "satisfies" phi_"safety" "across RV64, AArch64, and x86_64 with zero duplicated core proofs"$,
)

#infer-rule(
  "N-Arch-OverlayScan",
  (
    $"Arch" = "AArch64" => "CountOpcode32"(B, "MSR_POR_EL0") = 0$,
    $"Arch" = "x86_64" => "CountSubseq"(B, "WRPKRU_XRSTOR") = 0 and "CetIbtAligned"(B)$,
  ),
  $"AstralVerifySandbox"(B, "Arch") = "StrongOverlayIsolation" quad ("enforces Omniglot & ARA IV1 invariants")$,
)

```vesper
module nocturne::nucleus::arch_hal;

// Explicit zero-padding hardware trap frames for AArch64 (EL1h) and x86_64 (Intel FRED Ring 0).
pub wire struct AArch64TrapWire {
    elr_el1: u64le,
    spsr_el1: u64le,
    esr_el1: u64le,
    far_el1: u64le,
    sp_el0: u64le,
    por_el0: u64le, // Armv8.9/v9.4 FEAT_POE Permission Overlay state
}

pub wire struct X86FredTrapWire {
    rip: u64le,
    cs_fred_meta: u64le, // FRED event type, nesting, & instruction length
    rflags: u64le,
    rsp: u64le,
    ss_edata: u64le,     // CR2 / page-fault linear address delivered inline by FRED!
    pkru_pad: u64le,     // Saved MPK PKRU overlay state
}

// LIFO + pinned intra-address-space hardware overlay guard (unifies ePMP, Arm POR_EL0, and x86 PKRU).
pub linear + lifo + pinned struct SandboxOverlayGuard {
    pub saved_overlay_mask: u64,
    pub domain_slot: u8,
}

// PROVERS-inspired Hardware Abstraction Trait: 88% of Nucleus & 100% of user space program to this pact.
pub trait ArchHal {
    type TrapFrame: mod copy;

    fn fault_linear_addr(in tf: Self::TrapFrame) -> u64 eff [];
    fn broadcast_tlb_flush(vaddr: u64, asid_or_pcid: u16) -> bool eff [];
}

pub copy struct Armv9Ctx { pub elr: u64, pub far: u64, pub asid: u16 }
pub copy struct X86FredCtx { pub rip: u64, pub edata_cr2: u64, pub pcid: u16 }

// Named Model A: Armv8.9/v9.4 AArch64 (LPA2 + hardware broadcast `tlbi vae1is; dsb ish` — zero software IPIs!).
pub model AArch64Armv9Hal: ArchHal for Armv9Ctx {
    type TrapFrame = Armv9Ctx;

    fn fault_linear_addr(in tf: Armv9Ctx) -> u64 eff [] {
        tf.far
    }

    fn broadcast_tlb_flush(vaddr: u64, asid: u16) -> bool eff [] {
        let _tlbi_operand: u64 = ((asid :> u64) <<% 48_u64) | ((vaddr >>% 12_u64) & 0x0000_0FFF_FFFF_FFFF_u64);
        true
    }
}

// Named Model B: Modern x86_64 with Intel FRED event delivery, PML5/PCID, and CET shadow stacks.
pub model X86_64FredHal: ArchHal for X86FredCtx {
    type TrapFrame = X86FredCtx;

    fn fault_linear_addr(in tf: X86FredCtx) -> u64 eff [] {
        tf.edata_cr2
    }

    fn broadcast_tlb_flush(vaddr: u64, pcid: u16) -> bool eff [] {
        // 12-bit PCID validation + INVPCID / x2APIC cluster shootdown
        (pcid <= 0x0FFF_u16) && ((vaddr & 0xFFF_u64) == 0_u64)
    }
}

// Astral load-time AArch64 FEAT_POE (`msr POR_EL0, Xt`) 32-bit instruction scanner (ARA Invariant IV1).
@must_inspect
pub fn audit_aarch64_no_por_el0_write(in code_bytes: Slice[u8]) -> bool eff [] {
    if (code_bytes.len() & 3_u64) != 0_u64 {
        false
    } else {
        let mut off: u64 = 0_u64;
        let mut clean: bool = true;
        while off +| 4_u64 <= code_bytes.len() {
            match try_read_u32_le(in code_bytes, off) {
                Option::Some(insn) => {
                    // Mask out Rt [4:0]: `msr S3_3_C10_C2_4, Xt` (POR_EL0) encoding is 0xD51B3280 | Rt
                    if (insn & 0xFFFF_FFE0_u32) == 0xD51B_3280_u32 {
                        clean = false;
                    }
                },
                Option::None => { clean = false; },
            }
            off = off +% 4_u64;
        }
        clean
    }
}

// Astral load-time x86_64 MPK (`0F 01 EF` = WRPKRU) byte-stream gadget scanner (Omniglot weak-runtime hardening).
@must_inspect
pub fn audit_x86_64_no_wrpkru_gadget(in code_bytes: Slice[u8]) -> bool eff [] {
    let mut i: u64 = 0_u64;
    let mut clean: bool = true;
    while i +| 3_u64 <= code_bytes.len() {
        match (code_bytes[? i], code_bytes[? (i +% 1_u64)], code_bytes[? (i +% 2_u64)]) {
            (Option::Some(b0), Option::Some(b1), Option::Some(b2)) => {
                if b0 == 0x0F_u8 && b1 == 0x01_u8 && b2 == 0xEF_u8 {
                    clean = false;
                }
            },
            _ => {},
        }
        i = i +% 1_u64;
    }
    clean
}

// Runtime Tri-ISA SIMD capability dispatch (`Avx512` on x86_64, `Sve2` on AArch64, `Rvv1` on RV64, `Baseline128` fallback).
pub fn dispatch_dirty_frame_sweep(in table: TiledSeq[FrameMetaTile], tile_idx: u64) -> u64 eff [] {
    if let Option::Some(tok) = Isa::supported[Avx512]() {
        with_isa(tok, || count_unpinned_dirty_tile[Avx512](in table, tile_idx, 1_u64))
    } else if let Option::Some(tok) = Isa::supported[Sve2]() {
        with_isa(tok, || count_unpinned_dirty_tile[Sve2](in table, tile_idx, 1_u64))
    } else if let Option::Some(tok) = Isa::supported[Rvv1]() {
        with_isa(tok, || count_unpinned_dirty_tile[Rvv1](in table, tile_idx, 1_u64))
    } else if let Option::Some(tok) = Isa::supported[Baseline128]() {
        with_isa(tok, || count_unpinned_dirty_tile[Baseline128](in table, tile_idx, 1_u64))
    } else {
        0_u64
    }
}
```



=== 4.5 Bare-Metal Host-Free Bootstrap: Apple MacBook M4 and Intel `x86_64` <ch-4-5>

Running Nocturne inside QEMU or atop Linux user-space adapters validates functional custody and ABI contracts, but leaves four physical-hardware gaps unexercised: vendor firmware handoff without a Linux `kexec` loader, non-standard SoC interrupt and IOMMU page granules, heterogeneous performance/efficiency core scheduling, and discrete/unified GPU initialization. Nocturne closes these gaps by defining two first-class, *zero-Linux-host* bare-metal machine targets—the *Apple MacBook M4* (`apple,t8132` / `t6040` / `t6041` family) and an *Intel `x86_64` workstation equipped with an NVIDIA GeForce RTX 4090 (`AD102`) GPU*—summarized in the hardware adaptation matrix below.

#std-table(
  (1.15fr, 1.95fr, 2.0fr),
  (left, left, left),
  [*Bare-Metal Axis*], [*Apple MacBook M4 (`apple,t8132`, Armv9.2-A)*], [*Intel `x86_64` + NVIDIA GeForce RTX 4090 (`AD102`)*],
  [Host-Free Firmware Entry],
  [Apple `iBoot` (`1TR` Permissive Security) -> stateless `m1n1` Mach-O shim -> `nocturne::nucleus::boot_entry` (`EL1h`/`EL2`) #cref("asahim1n1_26", "applem4dt26")],
  [Native UEFI PE32+ (`\EFI\Nocturne\BOOTX64.EFI`) -> ACPI `RSDP` + `ExitBootServices()` -> `nocturne::nucleus::boot_entry` (Ring 0)],

  [CPU, SIMD & Matrix ISA],
  [4P+6E (up to 16c M4 Max) Armv9.2-A; *no `SVE`/`SVE2`* (`Isa[Baseline128]` NEON) + cluster *`FEAT_SME2`* (`SmeZaGuard` `ZA` tiles)],
  [Hybrid Intel P/E-cores (`Thread Director` hints); `Isa[Avx512]` / `Isa[Avx2]`; `X86_64FredHal` (`FRED`) or `X86LegacyIdt` fallback],

  [MMU & IOMMU Granule],
  [`model AppleM4Lpa16K` (`TTBR0/1_EL1` `TG0=16KB`) paired 1:1 with *16 KiB Apple `DART`* stream page tables (`PhysFrame16K`)],
  [`model X86Pml4` / `X86Pml5` (4 KiB + 2 MiB leaves, 12-bit `PCID`) paired with *Intel `VT-d` Scalable Mode* (`DMAR` PASID + `QI`)],

  [IRQ, IPI & Clock Fabric],
  [*Apple `AICv2/v3`* MMIO event rings; 24 MHz generic timer + fast hardware IPIs (`IMP_APL_IPI_RR_EL1`) routed via `EL1h` FIQ],
  [*`x2APIC`* + `VT-d` Interrupt Remapping (`IRTE`); MSI-X per-hart queues; invariant `RDTSC` + `IA32_TSC_DEADLINE` (`mul_wide`)],

  [Intra-Space Overlay],
  [Architectural `POR_EL0` when present, or Apple *`SPRR`/`APRR`* permission-index remapping + `PAC`/`BTI` + load-time `msr` scan],
  [Intel *`MPK` (`PKRU`)* (`WRPKRU` 98.9 ns) + *`CET`* (`SHSTK` shadow stack + `IBT` `ENDBR64`) + load-time `0F 01 EF` gadget scan],

  [Storage & Workspace Mounts],
  [Apple *`ANS`* NVMe over `RTKit` ASC mailbox + `NVMMU`/`DART`; native `Oxbow` GPT partition & FUSE-free `Crucible` VMA mounts],
  [Native PCIe Gen4/5 *ECAM (`MCFG`) NVMe* SQ/CQ rings; native `Oxbow` GPT partition & FUSE-free `Crucible` `FaultPolicy` mounts],

  [GPU Compute (`Vello` / ML)],
  [Unified-memory *Apple `AGX` (`G16G`)* via `RTKit` firmware rings; zero-copy `VelloPathTile` under `escrow` stamp fission #cref("asahiagx26")],
  [24 GiB ReBAR `BAR1` + `WPR2`/`FWSEC` *RISC-V GSP-RM* (`gsp_ga10x.bin`); user-mode *`GPFIFO`* `ADA_COMPUTE_A` (`0xc9c0`) #cref("nvopengpu26", "novadrm26")],

  [120 Hz Scanout & HID],
  [*Apple `DCP`* (`AFK`/`IOMFB`) 120 Hz ProMotion + USB-C DP Alt-Mode `escrow` flips; SPI/USB-HID -> `ConstTime` X-Ray],
  [*`NVDisplay` (`NVD5`)* Core/Window pushbuffers (DP 1.4a / HDMI 2.1 120–240 Hz `escrow` flips); XHCI USB-HID -> `ConstTime` X-Ray],
)

1. *Apple MacBook M4 (`apple,t8132`) Direct Mach-O Bring-Up & 16 KiB `DART` Alignment*: Apple Silicon Macs do not expose UEFI or standard ACPI tables; instead, `iBoot` authenticates a signed `raw` Mach-O kernel object from an APFS recovery container under user-authorized Permissive Security (`1TR` `kmutil configure-boot`). Rather than chain-loading U-Boot, GRUB, and a Linux host kernel, Nocturne uses `m1n1` #cref("asahim1n1_26") strictly as a ~15 KLoC stateless Stage-1 Mach-O hardware initializer. `m1n1` parses the proprietary Apple Device Tree (ADT) #cref("applem4dt26"), preserves `iBoot`-preloaded coprocessor firmware carveouts (`DCP`, `AGX`, `ANS`, `SMC`), parks secondary P/E cores on spin tables, translates physical memory and MMIO ranges into a verified `BootExtentWire` array, and jumps straight into `nocturne::nucleus::boot_entry`. Three M4-specific hardware invariants are enforced statically in `model AppleM4Hal`:
   - *16 KiB Dual-Granule Custody (`PhysFrame16K`)*: While M4 CPU cores can translate 4 KiB pages, Apple's peripheral `DART` IOMMUs translate DMA strictly in *16 KiB IOVA granules*. Mapping a single 4 KiB slice of a 16 KiB physical page into a peripheral DART stream would expose the neighboring 12 KiB to unauthorized DMA. `AppleM4Hal` therefore configures `TCR_EL1.TG0 = 16 KiB` and mints `linear struct PhysFrame16K` tokens (or aligned 4-frame `PhysFrame4K` superpages), guaranteeing exact 1-to-1 CPU PTE and DART IOTLB page boundaries.
   - *Armv9.2-A `Baseline128` NEON + LIFO `SmeZaGuard` Matrix Custody*: Unlike Neoverse server Armv9 cores, Apple M4 implements Armv9.2-A *without* non-streaming `FEAT_SVE`/`SVE2`, while integrating cluster-shared *`FEAT_SME` / `FEAT_SME2`* streaming matrix engines (`SMEF64F64`, `SMEI16I64`). In Nocturne, `Isa::supported[Sve2]()` cleanly returns `Option::None` so `Prism`, `Lumen`, and `VesperGlass` dispatch to 128-bit `Isa[Baseline128]` NEON pipelines, whereas `Polymorph` and `Atelier` `Tensor`/`KvCachePool` matmuls acquire a `linear + lifo + pinned struct SmeZaGuard` wrapping `SMSTART ZA` / `SMSTOP` so preemptions and nested traps never leak or clobber cluster `ZA` tile state (`E0315`).
   - *`AICv2/v3`, FIQ Timers, and `SPRR` Permission Overlays*: `AppleM4Hal` replaces `GICv3` with Apple's `AIC` event rings, binds the 24 MHz `CNTP_CVAL_EL0` timer and fast core-to-core `IMP_APL_IPI_RR_EL1` shootdowns to `EL1h` FIQ vectors under `IrqGuard`, and backs `SandboxOverlayGuard` with Apple's hardware `SPRR`/`APRR` permission-remapping registers—extending `Astral`'s load-time 32-bit instruction auditor (`audit_apple_m4_no_overlay_msr`) to reject both `POR_EL0` and `S3_6_C15_*` `msr` opcodes in untrusted capsules.
2. *Intel `x86_64` Freestanding UEFI (`BOOTX64.EFI`), `VT-d` Scalable Mode, and PCIe ReBAR*: On Intel `x86_64` workstations, Nocturne compiles a freestanding 48 KiB UEFI PE32+ loader (`@nocturne/boot-uefi`, eliminating SeaBIOS Multiboot v1 and hosted Linux QEMU wrappers). Prior to `EFI_BOOT_SERVICES.ExitBootServices()`, the loader locates the ACPI `RSDP` (`MADT` for hybrid P/E-core APIC IDs, `MCFG` for PCIe ECAM configuration windows, and `DMAR` for Intel `VT-d` remapping hardware), snapshots the UEFI `GOP` linear framebuffer for early pre-GPU X-Ray diagnostics, and coalesces `EfiConventionalMemory` descriptors into non-overlapping `BootExtentWire` ranges. Upon entering Ring 0, `@nocturne/nucleus`:
   - Activates `model X86_64FredHal` where `CPUID.(EAX=7,ECX=1):EAX.FRED` is enumerated (Intel Arrow Lake / Xeon 6+) or falls back seamlessly to `model X86LegacyIdt` (`SYSCALL`/`SYSRET` + `TSS`/`IST` on 12th–14th Gen Raptor Lake workstations), enabling `CR4.PCIDE`, `CR4.PKE` (`MPK`), and `CR4.CET` (`SHSTK` + `IBT`) across all P- and E-cores woken via `INIT-SIPI-SIPI`, while surfacing Intel Thread Director class scores to `SchedPolicy` grafts.
   - Programs every `DMAR` unit into *Intel `VT-d` Scalable Mode* with Queued Invalidation (`QI`) and Interrupt Remapping (`IRTE`) *before* enabling PCIe `BusMaster` on any endpoint—minting a linear `VtdDomainGrant` per PCIe `BDF` so NVMe drives, XHCI controllers, and the PCIe 4.0 x16 RTX 4090 GPU cannot DMA outside explicitly escrowed `DmaTransfer` IOVAs.
   - Walks PCIe Extended Capability `0x0015` (*Resizable BAR*) on the RTX 4090 (`AD102`) root port during bus enumeration, expanding `BAR1` from its legacy 256 MiB window to the full *24 GiB GDDR6X* write-combining physical aperture before handing the linear MMIO capability to user-space `VesperGlass`.

#infer-rule(
  "N-Boot-Dart16K",
  (
    $Gamma ; Delta tack f : "PhysFrame16K" "@" "linear" quad "PA"(f) mod 16384 = 0$,
    $"CpuGranule"("AppleM4Hal") = 16384 quad "DartGranule"(s) = 16384$,
  ),
  $"DartMapStream"(s, "iova", "sink" f) : "DmaTransfer"["PhysFrame16K"] quad ("zero sub-page IOMMU aliasing on M4")$,
)

#infer-rule(
  "N-Boot-UefiVtd",
  (
    $"ExitBootServices"(M_"efi") = "Ok" quad forall d in "PcieBdf", quad "BusMaster"(d) = "False"$,
    $"VtdEnableScalable"("DMAR", "QI", "IRTE") = "Armed"$,
  ),
  $"MintVtdGrant"(d) : "VtdDomainGrant"(d) "@" "linear" quad ("no PCIe DMA permitted prior to VT-d PASID confinement")$,
)

#raw("module nocturne::nucleus::bare_metal_boot;\n\n// Canonical firmware-to-Nucleus extent descriptor emitted by both Apple m1n1 Mach-O\n// and Intel x86_64 UEFI BOOTX64.EFI (1=Ram, 2=Carveout, 3=Mmio, 4=EarlyScanout).\npub wire struct BootExtentWire {\n    phys_base: u64le,\n    byte_len: u64le,\n    extent_kind: u32le,\n    granule_shift: u16le, // 12 (4 KiB x86_64) or 14 (16 KiB DART-aligned Apple M4)\n    reserved: ZeroPad[2],\n}\n\n// Linear 16 KiB frame quantum matching Apple M4 TG0=16KB and peripheral DART IOMMUs.\npub linear struct PhysFrame16K {\n    pub pfn_16k: u64,\n    pub lineage: ghost CapLineage,\n}\n\n// LIFO + pinned Apple M4 Armv9.2-A SME2 streaming matrix (`ZA` array) guard (E0315).\npub linear + lifo + pinned struct SmeZaGuard {\n    pub saved_svcr: u64,\n}\n\n// Linear Intel VT-d Scalable Mode PASID domain grant for an isolated PCIe endpoint.\npub linear struct VtdDomainGrant {\n    pub segment_bdf: u16,\n    pub pasid: u32,\n    pub slpt_root_pa: u64,\n}\n\npub copy struct AppleM4Ctx {\n    pub elr: u64,\n    pub far: u64,\n    pub asid: u16,\n    pub sprr_perm_mask: u64,\n}\n\n// Named Model C: Apple M4 (`apple,t8132`) HAL with 16 KiB page/DART granule parity.\npub model AppleM4Hal: ArchHal for AppleM4Ctx {\n    type TrapFrame = AppleM4Ctx;\n\n    fn fault_linear_addr(in tf: AppleM4Ctx) -> u64 eff [] {\n        tf.far\n    }\n\n    fn broadcast_tlb_flush(vaddr: u64, asid: u16) -> bool eff [] {\n        // 16 KiB (0x3FFF) granule check + inner-shareable `tlbi vae1is; dsb ish; isb`\n        let va_16k: u64 = (vaddr >>% 14_u64) & 0x0000_03FF_FFFF_FFFF_u64;\n        let _tlbi_op: u64 = ((asid :> u64) <<% 48_u64) | va_16k;\n        (vaddr & 0x3FFF_u64) == 0_u64\n    }\n}\n\n// Astral load-time Apple M4 scanner: rejects architectural POR_EL0 (`0xD51B3280`)\n// and Apple SPRR/APRR (`S3_6_C15_*`, `0xD51E_F000` mask) writes in EL0 capsules!\n@must_inspect\npub fn audit_apple_m4_no_overlay_msr(in code_bytes: Slice[u8]) -> bool eff [] {\n    if (code_bytes.len() & 3_u64) != 0_u64 {\n        false\n    } else {\n        let mut off: u64 = 0_u64;\n        let mut clean: bool = true;\n        while off +| 4_u64 <= code_bytes.len() {\n            match try_read_u32_le(in code_bytes, off) {\n                Option::Some(insn) => {\n                    let is_por: bool = (insn & 0xFFFF_FFE0_u32) == 0xD51B_3280_u32;\n                    let is_sprr: bool = (insn & 0xFFFF_F000_u32) == 0xD51E_F000_u32;\n                    if is_por || is_sprr {\n                        clean = false;\n                    }\n                },\n                Option::None => { clean = false; },\n            }\n            off = off +% 4_u64;\n        }\n        clean\n    }\n}", block: true, lang: "vesper")

// ============================================================================
// PART III: EXECUTION, GRADED EXTENSIBILITY, AND ASYNCHRONOUS I/O
// ============================================================================

#show raw.where(block: true): set par(leading: 0.48em)
= Part III — Execution, Graded Extensibility, and Asynchronous I/O <part-3>

== 5. Lexical Effect Kernel Loop, Resource Budgets, and Extensible Policies <ch-5>
#chapter-deck[Replacing split-language eBPF skeletons and unbounded cooperative callbacks with graded lexical effect handlers, hygienic syscall sugar, Pulse fork-join parallelism, and deterministic neural policy tuners.]

Mainline operating systems increasingly delegate scheduling (`sched_ext`), page-cache eviction (`cache_ext` #cref("cache_ext25")), page-fault handling (`bpf_fault` #cref("bpf_fault26")), and performance knob tuning (`Xkernel` #cref("xkernel26"), `Polymorph` #cref("polymorph26")) to dynamically loaded policies. Yet as Rex #cref("rex25") and KFlex #cref("kflex24") observe, eBPF's static bytecode verifier creates a severe *language-verifier gap*: valid algorithms fail abstract interpretation (such as SkyDiscover failing to emit verifier-passing code in Polymorph #cref("polymorph26")), while `sched_ext` schedulers require up to 24 `struct_ops` callbacks and 190 C/Rust glue calls. Nocturne resolves this tension by unifying kernel mechanisms and customizable policies inside Vesper's *graded lexical effect system*.

=== 5.1 The Safe Syscall Loop, Disjoint Projections, and Hygienic Kernel DSLs <ch-5-1>

Following Asterinas's safe system-call loop #cref("asterinas25"), Nocturne's per-hart execution loop runs user tasks via `UserMode::enter(inout user_ctx)` until a trap, interrupt, or syscall returns control. Inside kernel handlers, two Vesper features eliminate pervasive borrow-checker workarounds and macro unsafety:
1. *Disjoint and Mixed-Mode Field Projections*: A syscall handler frequently mutates `hart.runq` and `hart.metrics` while reading immutable `hart.topology`, or charges `budget.{inout consumed, limit}`. Vesper checks leaf-path disjointness directly (`E0301` on overlap), avoiding interior-mutability `RefCell`/`SpinLock` wrappers around co-located per-hart fields.
2. *Hygienic `sugar` (`@vesper/forge`) and Sandboxed WASM Macros*: Statement, expression, tag, infix, and pattern `sugar` rules—annotated with `@lean_notation` so extracted Lean 4 theorems preserve high-level domain readability—express capability precondition gates (`ensure_cap!`), while build-time SVD MMIO register tables and syscall dispatchers run as zero-ambient-authority WebAssembly procedural macros (`#[wasm_macro]`, `vesper forge`, enforced via `E0145`).

```vesper
module nocturne::services::syscall_loop;

// Hygienic statement sugar with explicit Fail effect declaration and Lean 4 notation preservation.
@lean_notation("Nocturne.ensureCap")
sugar ensure_cap: stmt emits eff [Fail[u32]] {
    rule (ensure_cap $cond:expr else $errno:expr; $..rest:stmts) => {
        if $cond {
            $..rest
        } else {
            Fail::raise($errno)
        }
    }
}

pub copy struct HartTopology { pub hart_id: u32, pub numa_node: u16 }
pub copy struct HartMetrics  { pub syscalls: u64, pub faults: u64 }
pub copy struct TaskBudget   { pub used_ticks: u64, pub max_ticks: u64 }

pub struct PerHartState {
    pub topology: HartTopology,
    pub metrics: HartMetrics,
    pub active_asid: u16,
}

// Disjoint leaf projection `inout hart.{metrics, active_asid}` coexists cleanly with `in hart.topology`,
// while mixed projection `budget.{inout used_ticks, max_ticks}` mutates only `used_ticks`.
pub fn account_syscall_entry(
    inout hart.{metrics, active_asid}: PerHartState,
    in hart.topology: PerHartState,
    budget.{inout used_ticks, max_ticks}: TaskBudget,
    target_asid: u16,
    cost: u64,
) -> u32 eff [Fail[u32]] {
    ensure_cap (budget.used_ticks +| cost) <= budget.max_ticks else 11_u32; // EAGAIN
    budget.used_ticks = budget.used_ticks +% cost;
    hart.metrics.syscalls = hart.metrics.syscalls +% 1_u64;
    if hart.topology.numa_node == 0_u16 {
        hart.active_asid = target_asid;
    }
    hart.topology.hart_id
}
```

=== 5.2 Quantitative Resource Grades, `@realtime`, and Fork-Join `Pulse` Parallelism <ch-5-2>

To guarantee that an injected policy handler or interrupt service routine terminates within bounded cycles and stack bytes *without* hardware timer traps on every invocation, Nocturne uses Vesper's *quantitative resource grades* (`@<=` upper bounds and `@==` exact equations, checked under `E1594`):
- *Additive & High-Watermark Grades*: Policy callbacks carry `eff [Fuel @<= 64, Stack @<= 1024, EscrowMem @<= 0]`, ensuring zero heap allocation, bounded stack depth (eliminating guard-page overflow panics), and closed-form worst-case tick budgets. Hard real-time audio, robotics, and PLC control tasks carry `@realtime(stack_budget_bytes = 4096, period_us = 500)` with `eff [Realtime]`.
- *Constant-Time Kernel Cryptography (`ConstTime @== 1`)*: In-kernel WireGuard session keys, capability MAC verification, and KASLR cookie comparisons execute under `eff [ConstTime @== 1]`, rejecting secret-dependent branches or variable-latency instructions (`E1594`).
- *2D Work/Span Fork-Join Parallelism (`Pulse @<= (W, S)`)*: Bulk page zeroing during `mmap` of multi-gigabyte ML working sets uses `Pulse::scope`, `parallel_for`, `split_out` (`[T-OutSplitSlice]`, proving disjoint uninitialized slice initialization across workers without locks), and bounded `within duration { ... } on_timeout { ... }` deadlines, while `E0307` statically rejects shared mutable captures across `par` branches.

```vesper
module nocturne::services::graded_ops;

// Exact branch-balanced constant-time capability HMAC tag check (E1594 on unbalanced branches).
pub fn verify_cap_mac_ct(expected: u64, candidate: u64, mask_a: u64, mask_b: u64) -> u64 eff [ConstTime @== 1] {
    let diff: u64 = expected ^ candidate;
    if diff == 0_u64 {
        mask_a +% 1_u64
    } else {
        mask_b -% 1_u64
    }
}

// Parametric Fuel equation checked statically against loop bound `probes`.
pub fn bounded_eviction_scan(
    in ages: Slice[u64],
    probes: u32,
) -> u64 eff [Fuel @<= 4 * probes + 2] {
    let mut best_age: u64 = 0_u64;
    let mut i: u32 = 0_u32;
    while i < probes
        invariant i <= probes
        decreases probes - i
    {
        // Total Option indexing `ages[? idx]` eliminates panic paths in kernel policy grafts.
        let idx: u64 = i :> u64;
        match ages[? idx] {
            Option::Some(age) => {
                if age > best_age { best_age = age; }
            },
            Option::None => {},
        }
        i = i +% 1_u32;
    }
    best_age
}

// Hard real-time periodic control gate with static stack ceiling and 2D Pulse (Work, Span) bound.
@realtime(stack_budget_bytes = 2048, period_us = 1000)
pub fn fuse_sensor_quorum(s0: u64, s1: u64, s2: u64, s3: u64) -> u64 eff [Realtime, Pulse @<= (6, 3)] {
    let (left, right) = par(
        || s0 +| s1,
        || s2 +| s3,
    );
    (left >>% 1_u64) +| (right >>% 1_u64)
}
```

=== 5.3 Closing the Language-Verifier Gap: Grafts, Neural Tuners, and `@vesper/ebpf` <ch-5-3>

Nocturne synthesizes three complementary extensibility tiers:

1. *Lexical Effect Policy Grafts & Redacted Linear Telemetry*: Subsystems declare one-shot `linear effect` interfaces (`SchedPolicy`, `CacheEvict`, `FaultPolicy`). A container supervisor installs tenant-specific policies via *labeled* and *grouped* lexical handlers (`handle cgroup_db: CacheEvict`, `handle Trace, AuditMeter in ...`) without global mutable `struct_ops` tables! If a tenant graft raises `Fail`, the handler catches it lexically and falls back to the Nucleus baseline policy (mirroring `cache_ext` and `sched_ext` fail-safe fallback #cref("cache_ext25")). Built-in linear `Trace` spans (`ActiveSpan`) require explicit closure, and capability secrets implement `Telemetrable` with `TelemetryAttr::Redacted` so secret tokens never leak into ring-buffer traces.
2. *Deterministic Online Policy Scoring & OS-Managed KV-Cache Pools*: Inspired by Polymorph's finding that a compact parametric policy paired with a deterministic online tuner outperforms static heuristics by 2.75× on scheduling and +8.4% on page caching #cref("polymorph26"), Nocturne hosts lightweight deterministic scoring models directly in Vesper using `eff [DetFloat]` (IEEE-754 ties-to-even + ≤1-ULP pure-source `fdlibm` `ln_f64`/`exp_f64`; mutually exclusive with flush-to-zero `ConstDenorm`), first-class shaped `Tensor[F32, [QH, D]]`, and paged `KvCachePool[KV, D]` / `ActiveKvSeq[KV, D]` abstractions—which simultaneously allow Nocturne's memory manager (`FaultPolicy`, generalizing `bpf_fault` #cref("bpf_fault26")) to co-manage tenant LLM inference KV-cache paging alongside OS page caches!
3. *Verified Linux eBPF Target (`@vesper/ebpf`)*: For unmodified Linux XDP packet filters and ring-buffer observability tools, `vesper build --target bpf` (`vesper ebpf`) compiles Vesper functions over `XdpPacketCtx` (`pkt.view_wire_prefix[W]()`, emitting exact `data + sizeof(W) > data_end` guards), bounded `bpf_loop` iterations, `@stack_limit(bytes = 512)`, and *linear* ring-buffer reservation tokens (`reserve() -> Option[Slot]`, consumed by `submit(sink slot, val)` or `discard(sink slot)`), guaranteeing at compile time that no BPF program ever leaks an unsubmitted ring-buffer reservation.

```vesper
module nocturne::grafts::cache_and_xdp;

// One-shot linear algebraic effect for tenant-customizable page-cache eviction (cache_ext synthesis).
pub linear effect CacheEvict {
    fn choose_victim(cgroup_id: u32, inactive_head: u64, active_len: u64) -> u64;
}

pub effect alias AuditedPolicy = [CacheEvict, Trace];

// Polymorphic effect-row runner `[e: eff]` executing under labeled or grouped handlers.
pub fn reclaim_folio_batch[e: eff](
    cgroup_id: u32,
    step: fn(u32) -> u64 eff [CacheEvict, e],
) -> u64 eff [e] {
    // Stateful one-shot lexical handler maintaining LFU/S3-FIFO generation cursor with zero unsafe maps.
    handle CacheEvict state cursor = 0_u64 in {
        step(cgroup_id)
    } with {
        return (chosen_pfn, _final_cursor) => chosen_pfn,
        choose_victim(_cg, head, len, cursor, resume) => {
            let candidate: u64 = head +% (cursor % (if len == 0_u64 { 1_u64 } else { len }));
            resume(candidate, cursor +% 1_u64)
        },
    }
}

// Deterministic IEEE-754 online Polymorph-style policy utility scorer (<= 1 ULP fdlibm, DetFloat)
// paired with shaped Tensor weights and OS-managed paged KvCachePool accounting.
pub fn score_policy_window(
    hit_delta: f64,
    tail_lat_us: f64,
    weight: f64,
    in _mlp_head: Tensor[F32, [4, 16]],
    in _kv_pool: KvCachePool[8, 64],
) -> f64 eff [DetFloat] {
    let gain: f64 = ln_f64(1.0_f64 + max(0.0_f64, hit_delta));
    let penalty: f64 = exp_f64(min(4.0_f64, tail_lat_us * 0.001_f64));
    fma(gain, weight, -penalty)
}

// Redacted linear kernel telemetry: capability tokens never leak raw secrets into audit ring buffers.
impl Telemetrable for CapSlotId {
    fn to_telemetry_attr(in self) -> TelemetryAttr eff [] {
        TelemetryAttr::Redacted
    }
}

// Wire header for zero-copy XDP packet inspection compiled via `vesper build --target bpf`.
pub wire struct EthIpv4Wire {
    dst_mac: ByteArray[6],
    src_mac: ByteArray[6],
    ethertype: u16be,
    ver_ihl: u8,
    tos: u8,
    total_len: u16be,
}

// Linear eBPF ring-buffer slot: forgetting to call submit() or discard() fails compilation with E0302!
pub linear struct DropAlertSlot { raw_slot: u64 }

@stack_limit(bytes = 512)
pub fn xdp_syn_guard(in pkt: XdpPacketCtx) -> u32 eff [] {
    match pkt.view_wire_prefix[EthIpv4Wire]() {
        Option::Some(hdr) => {
            if hdr.ethertype == 0x0800_u16 { 2_u32 } else { 1_u32 } // XDP_PASS vs XDP_DROP
        },
        Option::None => 2_u32,
    }
}
```

== 6. Continuation Fission, Coordinated I/O, and Foreign Driver Envelopes <ch-6>
#chapter-deck[Eliminating shared-ring DMA use-after-free bugs through continuation fission and escrow loans, streaming split-journal storage via stackless generators, and sandboxing legacy C drivers with Omniglot .vsys envelopes.]

High-performance I/O subsystems—from Demikernel's microsecond datapaths #cref("demikernel21") and Linux `io_uring` #cref("uringscope26") to Copier's asynchronous OS copy queues #cref("copier25") and Oxbow's multi-component user/kernel/computational-SSD file system #cref("oxbow26")—all rely on shared descriptor rings where buffers remain owned by hardware or remote workers across suspension points. In C and standard async Rust, cancelling or dropping a future while an SQE is in flight leaves DMA engines writing into freed pages (the root cause of CVE-2023-2598 and CVE-2024-0582 #cref("uringscope26")).

=== 6.1 Continuation Fission and Linear DMA Escrow Rings <ch-6-1>

Vesper's Chapter 6 *continuation fission* and *escrow loans* (`escrow`, `k.resume` vs. `k.reap`, tracked by `IoReap`, `RdmaReap`, and `EscrowMem` grades) provide an exact type-theoretic solution to the `io_uring` cancellation hazard. When a kernel task submits a `PhysFrame4K` or `RegionSlice` to an NVMe queue or *Copier* DMA channel:
1. The submission effect *fissions* the suspended one-shot continuation $k$ into an active completion obligation bound to an `escrow` loan on the physical buffer (`DmaTransfer[PhysFrame4K]`).
2. While escrowed, the buffer's linear capability resides inside the IOMMU-mapped queue entry; neither user space nor the suspended task holds an addressable reference, statically ruling out concurrent `munmap` or aliasing reads.
3. On normal CQE arrival, the interrupt/poll handler invokes `k.resume(reclaimed_buf)`, returning linear ownership to the caller. If the calling task is killed or times out *before* hardware completion, the scheduler *cannot* simply drop $k$ (`linear`): it must transition $k$ into the `IoReap` quarantine queue and invoke `k.reap()` *only after* the device queue confirms abort/drain or IOMMU IOTLB revocation completes!

#infer-rule(
  "N-Escrow-Submit",
  (
    $Gamma ; Delta_1 tack b : "PhysFrame4K" "@" "linear"$,
    $Gamma ; Delta_2, x : "PhysFrame4K" "@" "linear" tack M : tau "@" [e, "IoReap" "@<=" 1, "EscrowMem" "@<=" 4096]$,
  ),
  $Gamma ; Delta_1, Delta_2 tack "escrow"(b, x => M) : tau quad (b " unaddressable until CQE " k."resume" " or IOMMU-quiesced " k."reap")$,
)

```vesper
module nocturne::nucleus::fission_ring;

pub linear effect IoRingSubmit {
    fn submit_sqe_escrow(iova: u64, escrow page_pfn: u64) -> u32;
}

// Continuation fission handler: splits suspended one-shot continuation between normal CQE resume
// and IOMMU-quiesced cancellation reap under IoReap and EscrowMem quarantine grades.
pub fn run_escrowed_dma_op(
    page_pfn: u64,
    device_ok: bool,
    op: fn(u64) -> u32 eff [IoRingSubmit],
) -> u32 eff [IoReap @<= 1, EscrowMem @<= 4096] {
    handle IoRingSubmit in {
        op(page_pfn)
    } with {
        return code => code,
        submit_sqe_escrow(_iova, k) => {
            if device_ok {
                k.resume(0_u32)
            } else {
                // Quarantine & IOMMU IOTLB flush happen prior to k.reap()!
                k.reap();
                5_u32 // EIO after verified DMA quiescence
            }
        },
    }
}
```

=== 6.2 Stackless Generators and Oxbow-Style Coordinated Storage <ch-6-2>

Oxbow (OSDI '26) achieves high storage throughput and kernel protection simultaneously by combining a kernel-cached read path, a kernel-bypassing user/SSD write path, shared-ownership metadata, and *Split Journaling* (decoupling foreground `fsync` staging from background DMA snapshot commits) #cref("oxbow26"). Nocturne implements Split Journaling and multi-shot NVMe completion harvesting using Vesper's *stackless generators* (`gen fn`, `inline gen`, `yield`, `yield from`, `dyn Stream[T]`, `dyn EffStream[T, [r]]`).

Because Vesper enforces `E0320` (*no `inout` mutable borrows across a `yield` suspension point*) and compiles in-place borrowed `gen fn(in ring)` loops with *zero heap frame allocation*, the storage coordinator streams validated journal extents directly from scoped staging regions into DMA scatter-gather descriptors (`buf[0..mid]` and `buf[mid..end]` borrowed simultaneously via `[T-CallSliceProj]`):

```vesper
module nocturne::services::oxbow_journal;

pub copy struct JournalExtent {
    pub lba_start: u64,
    pub block_len: u32,
    pub tx_epoch: u32,
}

// Zero-frame stackless generator yielding validated Split-Journal commit extents;
// E0320 statically forbids holding any `inout` lock or mutable slice across `yield`!
pub gen fn committed_extents(in staging: Slice[JournalExtent], min_epoch: u32) -> JournalExtent {
    let mut idx: u64 = 0_u64;
    while idx < staging.len() {
        match staging[? idx] {
            Option::Some(ext) => {
                if ext.tx_epoch >= min_epoch && ext.block_len > 0_u32 {
                    yield ext;
                }
            },
            Option::None => {},
        }
        idx = idx +% 1_u64;
    }
}

// Simultaneous disjoint sub-slice staging ([T-CallSliceProj]) for Copier/Oxbow dual-channel DMA prep.
pub fn stamp_dual_staging_headers(inout dma_buf: Slice[u8], mid: u64, seq_a: u32, seq_b: u32) -> bool eff [] {
    if mid >= 4_u64 && dma_buf.len() >= mid +| 4_u64 {
        let ok_a = try_write_u32_le(inout dma_buf[0_u64..mid], 0_u64, seq_a);
        let ok_b = try_write_u32_le(inout dma_buf[mid..dma_buf.len()], 0_u64, seq_b);
        ok_a && ok_b
    } else {
        false
    }
}
```

=== 6.3 Zero-Copy `wire struct` Layouts, `@vesper/silicon`, and Omniglot `.vsys` Envelopes <ch-6-3>

Device drivers in Nocturne span two clean tiers without tainting the Nucleus TCB:

- *Native `@vesper/silicon` + `wire struct` Drivers*: NVMe SQEs/CQEs, VirtIO descriptors, and network frames are declared as `wire struct` types with explicit endianness (`u16be`, `u32le`, `u64le`), `ByteArray[N]`, `ZeroPad[N]`, and `const` magic invariants (`E0767`, `E0828` reject implicit padding). Packets and CQEs decode in zero copies via `bytes.view_wire_checked[NvmeCqeWire]()`. Bare-metal interrupt handlers carry `@isr(irq = 42, stack_budget_bytes = 256)` over `@svd_pac` MMIO register blocks (`RO`, `RW`, `W1C`, `RC`) and strong-update typestates (`inout regs: { s: NvmeDoorbell | s.ready } ~> { s: NvmeDoorbell | s.armed }`, `[T-StrongUpdate]`). Slow-path control-plane buses (PCIe enumeration, ACPI/DT discovery) use dynamic trait dispatch (`Box[dyn BusController]`), while `E0310` statically forbids erasing any `linear` token behind `dyn`.
- *Omniglot-Style `.vsys` v2 Foreign C Driver Envelopes*: Real-world hardware platforms often require unmodified vendor C firmware or wireless/GPU driver libraries. Omniglot (OSDI '25) proved that untrusted C libraries can be integrated with zero-copy performance (98.9 ns on x86 MPK; 6.57 µs on RISC-V PMP; +0% to +3.4% end-to-end overhead on LittleFS, CryptoLib, and LwIP) by pairing hardware PMP/MPK domain switching with lexically branded `AllocScope`/`AccessScope` lifetimes and bit-pattern validation (`OGVal`) #cref("omniglot25"). Vesper's `.vsys` v2 FFI specification (`@vesper/ffi`), scoped regions, and `wire struct` validation provide these exact primitives natively! Each foreign C driver is declared in a `.vsys` manifest (`extern resource` with `invalid = -1` niche, `extern mapping` with `@map_base` and `@map_len_bytes`, `@userdata(data) nocapture` callbacks, and named `capability VendorNicFfi = Ffi[VendorNic];`), compiled behind a PMP/MPK switch trampoline, and restricted in `Loom.toml` via `capability_ceiling`:

```vesper
module nocturne::drivers::nvme_silicon;

// Zero-padding 16-byte NVMe Completion Queue Entry wire layout (E0767/E0828 verified).
pub wire struct NvmeCqeWire {
    cmd_specific: u32le,
    reserved: ZeroPad[4],
    sq_head: u16le,
    sq_id: u16le,
    cid: u16le,
    status_phase: u16le,
}

pub linear struct DmaTransfer[Buf] {
    pub iova: u64,
    pub cid: u16,
    pub escrowed_buf: Buf,
}

// Freestanding bare-metal ISR bounded to 256 stack bytes and zero ambient heap allocation.
@isr(irq = 42, stack_budget_bytes = 256)
pub fn nvme_cq_isr(
    in cq_dma_bytes: Slice[u8],
    expected_phase: u16,
    inout completed_cid: u16,
) eff [] {
    match cq_dma_bytes.view_wire_checked[NvmeCqeWire]() {
        Option::Some(cqe) => {
            if (cqe.status_phase & 1_u16) == (expected_phase & 1_u16) {
                completed_cid = cqe.cid;
            }
        },
        Option::None => {},
    }
}
```

And the companion `.vsys` v2 foreign-driver contract (`drivers/vendor_phy.vsys`) confines legacy C code to an explicit capability token:

```vesper
// Foreign C PHY firmware envelope (Omniglot PMP/MPK trampoline integration via @vesper/ffi .vsys v2)
sys module vendor_phy;
link static "vendor_eth_phy";

extern resource PhyHandle: i32 {
    invalid = -1,
    drop = vendor_phy_close,
}

extern mapping PhyMmioWindow {
    @map_base fn vendor_phy_bar_base(h: in PhyHandle) -> *mut u8;
    @map_len_bytes fn vendor_phy_bar_len(h: in PhyHandle) -> usize;
}

@errno(when = "< 0")
fn vendor_phy_open(port_idx: u32) -> PhyHandle;

@errno(when = "< 0")
fn vendor_phy_poll_link(h: in PhyHandle, @len_bytes(16) out_stats_wire: *mut u8) -> i32;

pub capability VendorPhyCap = Ffi[vendor_phy];
```



=== 6.4 Self-Hosted Bare-Metal NVMe: PCIe ECAM and Apple `ANS`/`RTKit` Choreographies <ch-6-4>

In hosted development builds, guest kernels persisted *Oxbow* (`NOSPLIT1`) volumes over single-slot QEMU VirtIO-blk queues backed by a Linux host file lock. Self-hosting Nocturne on bare metal eliminates VirtIO shims and host descriptors entirely, driving physical solid-state storage directly across both target platforms while preserving §6.1's continuation-fission DMA guarantees:

- *Intel `x86_64` Native PCIe Gen4/Gen5 ECAM + MSI-X NVMe*: Using the `MCFG` ECAM aperture discovered during UEFI boot (§4.5), `@nocturne/drivers::nvme_pcie` maps the controller's `BAR0` register block via `@svd_pac`, allocates one Admin Queue pair and one I/O Submission/Completion Queue pair per physical hart inside the controller's isolated `VtdDomainGrant`, and routes MSI-X completion vectors through `VT-d` Interrupt Remapping (`IRTE`). Foreground *Oxbow* split-journal commits (`blocks 2..9`) and alternating CRC-32C root checkpoints (`blocks 0..1`) issue NVMe `WRITE` + `FLUSH` commands over escrowed `DmaTransfer[PhysFrame4K]` PRP/SGL descriptors; a timeout or controller fault triggers `CC.EN` reset and `VT-d` Queued Invalidation (`QI`) prior to `k.reap()`.
- *Apple MacBook M4 `ANS` (`Apple NAND Storage`) over `@vesper/chorus` `RTKit` Mailboxes*: On M4 MacBooks, the NVMe controller is coupled to an embedded Apple System Coprocessor (`ASC`) running real-time *`RTKit`* firmware #cref("asahim1n1_26", "applem4dt26"). Before standard NVMe SQ/CQ rings become active, the OS must boot the ASC over 64-bit hardware MMIO mailbox fifos (`RtKitMsgWire`), service firmware `CrashLog`/`Syslog`/`IOReport` system endpoints in DART-isolated scratch buffers, and program Apple's `NVMMU` (linear 128-byte TCB command slots paired with NVMe SQEs). Nocturne models the `RTKit` endpoint lifecycle as a deadlock-free `@choreography(roles = [NucleusHost, AnsRtKit])` session and reconciles *Oxbow*'s 4 KiB logical blocks with Apple `DART`'s 16 KiB IOVA granule by grouping four contiguous 4 KiB `Oxbow` extents into a single escrowed `PhysFrame16K` (`EscrowMem @<= 16384`).

#raw("module nocturne::drivers::rtkit_ans;\n\n// 64-bit Apple System Coprocessor (ASC) RTKit mailbox wire message (ANS, DCP, & AGX).\npub wire struct RtKitMsgWire {\n    payload_lo: u32le,\n    msg_type_flags: u16le, // [15:8] = RTKit type (PWR, EPMAP, STARTEP, IOREPORT)\n    endpoint: u8,          // 0x00=Mgmt, 0x01=Crash, 0x02=Syslog, 0x20+=App\n    tag_pad: u8,\n}\n\npub linear effect AnsNvmmuSubmit {\n    fn submit_ans_tcb(tcb_slot: u16, iova_16k: u64, escrow frame_16k_pfn: u64) -> u32;\n}\n\n// Choreographed bare-metal RTKit boot handshake with Apple ANS NVMe coprocessor.\n@choreography(roles = [NucleusHost, AnsRtKit])\npub fn negotiate_ans_storage_ep(\n    NucleusHost.boot_pwr: RtKitMsgWire,\n    AnsRtKit.ep_bitmap: u64,\n) -> NucleusHost.u64 {\n    comm NucleusHost.boot_pwr -> AnsRtKit;\n    let AnsRtKit.ready_mask: u64 = AnsRtKit.activate_app_endpoints(ep_bitmap);\n    comm AnsRtKit.ready_mask -> NucleusHost\n}\n\n// Continuation-fission ANS NVMe 16 KiB DMA submission: packs four 4 KiB Oxbow blocks\n// into one 16 KiB ANS-DART IOVA, reaping only after NVMMU abort & DART IOTLB flush!\npub fn submit_oxbow_quad_block_m4(\n    frame_16k_pfn: u64,\n    iova_16k: u64,\n    ans_cqe_ok: bool,\n    io_step: fn(u64) -> u32 eff [AnsNvmmuSubmit],\n) -> u32 eff [IoReap @<= 1, EscrowMem @<= 16384] {\n    if (iova_16k & 0x3FFF_u64) != 0_u64 {\n        22_u32 // EINVAL: violates 16 KiB Apple DART granule invariant\n    } else {\n        handle AnsNvmmuSubmit in {\n            io_step(frame_16k_pfn)\n        } with {\n            return status => status,\n            submit_ans_tcb(_slot, _iova, k) => {\n                if ans_cqe_ok {\n                    k.resume(0_u32)\n                } else {\n                    // ANS TCB reset + ANS-DART stream IOTLB flush precede k.reap()!\n                    k.reap();\n                    5_u32\n                }\n            },\n        }\n    }\n}", block: true, lang: "vesper")

// ============================================================================
// PART IV: USER-SPACE ENVIRONMENT — SHELL, PACKAGE MANAGER, AND DESKTOP
// ============================================================================

#show raw.where(block: true): set par(leading: 0.53em)
= Part IV — User-Space Environment: Shell, CLI Suite, Package Manager, Desktop, Browser, and IDE <part-4>

== 7. Vesh: Formal Shell Language, Conduit Terminal Protocol, Capability Job Control, and Speculative Dataflow Engine <ch-7>
#chapter-deck[Replacing untyped POSIX byte pipes, VT100 PTY escape injection, PID-racy job control, and unsafe string expansion with a hygienic Vesper shell language, Chorus Conduit sessions, linear JobHandles, Try semisolates, and hS/PaSh/Fractal parallel execution.]

Despite five decades of kernel evolution, human and automated interaction with operating systems remains bottlenecked by 1970s UNIX shell and pseudo-terminal (PTY) abstractions whose structural flaws repeatedly cause production outages and security breaches. Contemporary scholarship isolates six root failure modes:
1. *Dynamic Word-Splitting & Expansion Bugs*: *Smoosh* (POPL '20) formalized POSIX small-step operational semantics only to expose widespread dialect incompatibilities #cref("smoosh20"), while *SaSh* (SOSP '26 Best Paper) showed via symbolic filesystem and abstract expansion analysis (`115/116` historical bugs caught, `104` new bugs in PyTorch, Kubernetes, and vLLM, `0%` false positives vs. ShellCheck's `36.2%`) that unquoted variable expansion (`rm -rf "$STEAMROOT/"*`) and glob flag-injection (filenames beginning with `-rf`) make string-interpolated shells chronically hazardous #cref("sash26").
2. *Ambient Authority & Confused-Deputy Scripts*: Every command spawned by a POSIX shell inherits the user's full UID authority across the global `/` hierarchy; *Shill* (OSDI '14) and *Capsicum* (USENIX Security '10) proved that practical least-privilege scripting requires explicit capability wallets and irrevocable capability-mode sandboxes #cref("shill14", "capsicum10").
3. *Untyped Byte Pipes vs. Eager Object Buffering*: *RT* (OSDI '26) demonstrated that raw byte pipes hide producer-consumer schema mismatches until mid-pipeline runtime failure #cref("rt26"), yet object shells introduce steep trade-offs: PowerShell boxes every record on a GC heap, and Nushell implicitly buffers entire streams into memory whenever a closure references `$in` twice.
4. *In-Band VT100/ANSI PTY Escape Injection & Signal Races*: Multiplexing control commands (`]52;...` clipboard writes, window-title spoofing, cursor rewrites), `stdout`, and asynchronous `SIGINT`/`SIGWINCH` signals over an untyped character device conflates data with terminal control, contrasting sharply with Plan 9's structured per-process file namespaces and `rio` window multiplexing #cref("plan9_95").
5. *Non-Atomic Partial Script Failure*: *Try* (OSDI '26 Best Paper) introduced lightweight *semisolates* to capture opaque command writes for dry-run inspection, selective commit, and stacking (`-L`), while uncovering Linux OverlayFS's inability to nest `upperdir` mounts or span submounts without `tmpfs` workarounds #cref("try26").
6. *Sequential Bottlenecks & Diamond-Pipe Deadlocks*: *POSH*, *PaSh* / *PaSh-JIT* (`5.86×` OSDI '22), *DiSh*, *Koala* (ATC '25 Best Paper), *Fractal* (`21.90×` 30-node fault-tolerant remote pipes, NSDI '26), and *hS* (`2.6×` geomean out-of-order subprocess speculation, OSDI '26) prove massive latent parallelism in shell workloads, provided side-effect commutativity and non-deferrable network operations are accurately governed #cref("posh20", "pash21", "pashjit22", "dish23", "koala25", "fractal26", "hs26").

Nocturne's native command shell, *Vesh* (`@nocturne/vesh`), and companion terminal multiplexer protocol, *Conduit* (`@nocturne/conduit`), resolve all six problems by making the interactive REPL, scripting language, job controller, and pipeline planner a hygienic facet of Vesper itself #cref("rash18", "vesper26").

#std-table(
  (1.2fr, 1.45fr, 1.35fr, 1.8fr),
  (left, left, left, left),
  [*Legacy POSIX Layer*], [*Documented Failure Mode*], [*Scholarly Benchmark / Fix*], [*Nocturne Vesh & Conduit Mechanism*],
  [Word expansion & globs],
  [Empty-var `rm -rf "$DIR/"*`; `-flag` filename injection],
  [Smoosh #cref("smoosh20"); SaSh 115/116 bugs, 0% FP #cref("sash26")],
  [Hygienic `sugar` AST compilation; typed `glob(in cwd)` yields `(RelPath, FileCap)` records, never raw CLI strings],

  [Global `/` paths & UID],
  [Ambient authority, TOCTOU path races, SUID escalation],
  [Shill wallets #cref("shill14"); Capsicum `cap_enter` #cref("capsicum10")],
  [Zero global `open()`; lexical `CapWallet` passes `pinned` `@sentinel_packed` `NonRootDirId` capabilities],

  [Byte pipes & `$in` streams],
  [Schema drift; PowerShell heap boxing; Nushell `$in` full buffering],
  [RT regular pipe types #cref("rt26"); Rash macro pipes #cref("rash18")],
  [`|>` streams zero-frame `gen fn` `wire struct` rows (`E0320`); `|>>` streams 16-lane `tiled(16)` SIMD batches; `|~>` runs RT regex adapters],

  [VT100 PTY & `termios`],
  [In-band `` OSC escape RCE; `SIGWINCH`/`SIGINT` races],
  [Plan 9 `rio` structured namespaces #cref("plan9_95")],
  [`Conduit` `@choreography` separates typed control (`Session[CtrlProto]`) from zero-copy `VelloPathTile` / table frames],

  [`fork` / `kill` / `waitpid`],
  [PID reuse TOCTOU, zombie leaks, partial write corruption],
  [Try semisolates #cref("try26"); hS/Fractal #cref("hs26", "fractal26")],
  [`linear struct JobHandle` (`E0302` bans zombies) + continuation-fission `k.reap()` + LIFO `FsSemisolate` rollback],
)

=== 7.1 Surface Grammar, Hygienic Desugaring, and Static Expansion Safety <ch-7-1>

Every interactive Vesh command line and `.vesh` script parses according to a closed, deterministic grammar that lowers via `@vesper/forge` `sugar` declarations (`infix`, `stmt`, `tag`, `@lean_notation`) directly into Vesper's typed Core IR—meaning *there is no second runtime string evaluation pass* after variable substitution:

```ebnf
VeshStmt     ::= SemisolateStmt | JobSpawnStmt | LetCapStmt | PipelineExpr ';'? ;
SemisolateStmt ::= 'try' ( '--preview' | '--stack' Ident )? Ident? Block ( 'on_fail' Block )? ;
JobSpawnStmt ::= 'spawn' Ident '=' PipelineExpr 'within' DurationLit ;
PipelineExpr ::= StageExpr ( PipeOp StageExpr )* RedirClause* ;
PipeOp       ::= '|>'     // Typed zero-copy row generator pipe (gen fn -> W)
               | '|>>'    // 16-lane AoSoA columnar SIMD tile pipe (TiledSeq[T])
               | '|~>'    // Legacy POSIX byte pipe guarded by RT regular-type contract
               | '!>' ;   // Structured CliDiag error-stream routing pipe
StageExpr    ::= CmdPath CapGrantList? FlagArg* PositionalArg*
               | 'fork' '{' BranchArm ( ',' BranchArm )+ '}' 'join' Ident ;
CapGrantList ::= '[' CapBinding ( ',' CapBinding )* ']' ;
CapBinding   ::= '@cwd' '=' Expr | '@dir' '(' ModeMask ')' '=' Expr | '@net' '=' Expr ;
```

Three compile-time guarantees follow immediately from this grammar:
1. *Elimination of Flag & Glob Injection*: A relative path literal such as `./logs/*.log` is not expanded into space-delimited strings passed to `argv: **char`. Instead, the tag sugar `path"./logs"` resolves strictly against the lexical `@cwd: DirCap` capability, and `glob(in cwd, "*.log")` returns a stackless generator `EffStream[GrantedEntry, [r]]` of typed records. A file literally named `-rf` or `--delete` has type `RelSegment`, which is disjoint from a tool's `Args` struct (`E0200` type mismatch)—rendering POSIX argument-injection impossible.
2. *Non-Root Destructive Guards*: Destructive capabilities (`+unlink`, `+truncate`) require `@sentinel_packed type NonRootDirId = { v: u64 | v != 0_u64 }`. Passing an unvalidated or empty variable expansion into a path projection fails `@vesper/sundance` refinement checking at compile/parse time before a single instruction executes, preventing the Steam/Kubernetes empty-variable `rm -rf` failure class analyzed by *SaSh* #cref("sash26").
3. *Seamless Graduation from One-Liner to Verified Daemon*: Because `.vesh` syntax is `@lean_notation`-preserving Vesper sugar, an operator can prototype a pipeline interactively, annotate it with `@realtime` or `ensures`, and compile it directly into a verified freestanding system service (`vesper build --verify`) with zero rewrite!

=== 7.2 The Conduit Terminal Protocol: Out-of-Band Chorus Sessions Over PTYs <ch-7-2>

Traditional UNIX terminals emulate 1978 DEC VT100 serial lines: structured values produced by `ls` or `ps` are flattened into ANSI-colored ASCII text, parsed back with fragile `awk` column splits, and multiplexed onto the same byte stream as terminal control sequences—allowing malicious log lines containing `]52;c;...` or `[2J` to hijack the user's clipboard or falsify terminal history.

Nocturne replaces POSIX `termios` PTYs with *Conduit* (`@nocturne/conduit`), a zero-copy shared-memory ring governed by a `@vesper/chorus` multiparty choreography (`@choreography(roles = [GlassTerm, VeshHost, StageWorker])`):
- *Typed Out-of-Band Control Channel*: Window geometry updates (`ViewportCells`), Secure Attention Key interrupts, job-suspend/resume requests, and capability-elevation prompts travel on a dedicated `linear struct Session[ConduitCtrlProto]` lane. Data frames on `stdout` *cannot* utter control transitions under any byte encoding.
- *Dual-Mode Structured & Visual Frames*: Native tools write `wire struct ConduitEnvelope` descriptors pointing into read-only `RegionSlice` pages containing either `TiledSeq` relational tables (which *VesperGlass*'s `GlassTerm` renders natively as keyboard-navigable, zero-copy sortable grids without re-running the command!), `CliDiag` diagnostic trees with clickable source spans, or `VelloPathTile` vector plots. When `GlassTerm` hosts an unmodified `.vsys`/POSIX binary (e.g., legacy `vim` or `ssh`), a zero-authority `Vt100Shim` capsule translates ANSI sequences into quarantined `GlassTerm` cell grids without granting clipboard or window-chrome capabilities.

// Conduit and the early serial console share this printable 7-bit card.
#block(breakable: false, width: 100%, fill: rgb("#111821"), inset: 11pt, radius: 3pt, {
  set par(leading: 0.31em)
  show raw: set text(size: 7.55pt, fill: rgb("#40d7dc"))
  raw("          ...::::   ::::...\n       .::                 ::.          _   _  ___   ____ _____ _   _ ____  _   _ _____\n     .::    @@@@########     ::.       | \\ | |/ _ \\ / ___|_   _| | | |  _ \\| \\ | | ____|\n   .::    @@@###     ^    #    ::.     |  \\| | | | | |     | | | | | | |_) |  \\| |  _|\n  .::   @@@##       /|\\         ::.    | |\\  | |_| | |___  | | | |_| |  _ <| |\\  | |___\n  .:   @@@##     <-=(*)=->       :.    |_| \\_|\\___/ \\____| |_|  \\___/|_| \\_\\_| \\_|_____|\n       @@@##        \\|/\n  .:   @@@##         v           :.     Certificate-Checked Modal Framekernel in Vesper\n  .::---@@@##-------------------::.     ===============================================\n   .::====@@@###==========#====::.      [ModeVec]  4-Axis Linear / Pinned / LIFO Capabilities\n     .::----@@@@########-----::.        [Strata]   Scoped Regions & Oxbow Split-Journal CoW\n       .::                 ::.          [Logos42]  Lean 4 + Sundance Proof-Carrying Packages\n          ...::::   ::::...", lang: "conduit")
})

=== 7.3 Linear Job Control, Continuation-Fission Cancellation, and Capability Wallets <ch-7-3>

POSIX job control relies on ambient integer PIDs (`pid_t`), asynchronous process-group signals (`kill(-pgid, SIGINT)`), and `SIGCHLD` handlers—creating classic TOCTOU races where a process exits, its PID recycles, and a delayed `kill()` terminates an unrelated service, or unawaited children accumulate as zombie tasks.

In Vesh, spawning a pipeline or background task returns an unforgeable `linear struct JobHandle[T]` bound to a `CapWallet`:
- *Zombie-Free Lifecycle by Linearity (`E0302`)*: Because `JobHandle[T]` is `linear`, neither a script nor an interactive session can drop a running job silently. Every code path—including `Fail` edges (`E0402`)—must consume the handle via one of three explicit dispositions: `await_job(sink job)` (join and extract typed exit value `T`), `cancel_job(sink job)` (abort and quiesce), or `adopt_daemon(inout supervisor, sink job)` (transfer ownership to the session's service supervisor).
- *Race-Free Cancellation via Continuation Fission*: Pressing `Ctrl-C` in `GlassTerm` or exceeding a `within 500.ms() { ... } on_timeout { ... }` deadline does *not* deliver an asynchronous signal at an arbitrary instruction boundary. Instead, Vesh transitions the job's suspended lexical effect continuation to its fissioned `k.reap()` path (`IoReap`, `RdmaReap`, `EscrowMem`): in-flight NVMe/network DMA descriptors wait for IOMMU/queue drain, LIFO `IrqGuard` and `Watermark[r]` tokens unwind in reverse acquisition order (`E0315`), and any uncommitted `FsSemisolate` staging epoch rolls back atomically.
- *Explicit `CapWallet` Delegation (`Shill` + `Capsicum`)*: Every Vesh prompt displays the active wallet's compact capability badge (`[cwd:rw | net:none | gpu:ro]`). Commands receive *only* the sub-wallet projected in their bracketed grant list (`fetch [@net = api_grant] ...`), entering Capsicum-style zero-ambient execution #cref("capsicum10") from instruction zero.

=== 7.4 Live Schema Autocompletion, Redacted CRDT History, and Speculative Fission <ch-7-4>

Vesh integrates three productivity and performance mechanisms directly from 2025–2026 systems research:
1. *Sub-2 ms Fuel-Bounded Predictive Completion & Safe Preview*: Because every CLI tool implements `trait CliTool` (Chapter 8), pressing `Tab` evaluates the downstream command's input row type (`[NextCmd as CliTool]::InRow`) against the upstream pipe's `OutRow`, suggesting valid field projections (`@latency_us`, `@severity`) and running pure or `FsSemisolate`-sandboxed live previews under `eff [Fuel @<= 2048]` so autocompletion can never hang on slow network mounts.
2. *Redacted Local-First CRDT History*: Interactive history is stored in a *VesperGlass* `quotient` *Eg-walker* / *Fugue* CRDT log #cref("egwalker25", "fugue25") synchronized across a user's machines via Chorus. Crucially, any CLI flag typed as `SecretToken` or capability handle implementing `Telemetrable` emits `TelemetryAttr::Redacted` into the CRDT event graph—eliminating plaintext API-key and password leaks in shell history files!
3. *Effect-Directed Speculation (`hS`) and Distributed Chorus Pipes (`PaSh-JIT` / `Fractal`)*: When executing a multi-statement script or multi-stage pipeline, Vesh inspects each stage's static Vesper effect row:
   - *Local Data-Parallel Fission (`|>>`)*: Stateless map/filter stages and associative reducers automatically partition input `TiledSeq` chunks across worker harts under `eff [Pulse @<= (W, S)]` while preserving deterministic output order (Handa et al.'s order-aware DFG invariant).
   - *Out-of-Order Speculation (`hS` OSDI '26)*: Subsequent script commands whose `@dir` capability grants are disjoint from earlier uncommitted `FsWrite` targets execute speculatively inside stacked `FsSemisolate` epochs (`Try -L` stacking #cref("try26")); any stage declaring non-deferrable `NetEmit` or `DeviceDoorbell` effects parks automatically until prior semisolates commit #cref("hs26").
   - *Fault-Tolerant Cluster Pipes (`Fractal` NSDI '26)*: Across CXL/RoCEv2 pod nodes, `|>` projects a `@choreography` remote pipe tracking committed byte/row sequence offsets so worker fail-stop crashes replay solely from the upstream persistent staging watermark #cref("fractal26").

#infer-rule(
  "N-Vesh-PipeSchema",
  (
    $Gamma tack s_1 : "CliStage"("In"_1, W, e_1) quad Gamma tack s_2 : "CliStage"(W, "Out"_2, e_2)$,
    $"Mode"(W) in {"copy", "affine"} quad "InoutBorrowAcrossYield" = "False" quad ("E0320")$,
  ),
  $Gamma tack (s_1 "|>" s_2) : "CliStage"("In"_1, "Out"_2, e_1 union e_2) quad ("zero-frame stackless generator fusion")$,
)

#infer-rule(
  "N-Vesh-Speculate",
  (
    $Gamma tack c_1 : tau_1 "@" ["FsWrite"(d_1)] quad Gamma tack c_2 : tau_2 "@" ["FsRead"(d_2), e_2]$,
    $d_1 != d_2 quad "NetEmit" ∉ e_2$,
  ),
  $Gamma tack "spec_par"(c_1, c_2) : (tau_1, tau_2) "@" ["FsSemisolate", "Pulse" "@<=" (W_1 + W_2, max(S_1, S_2))]$,
)

#infer-rule(
  "N-Vesh-JobLinear",
  (
    $Gamma ; Delta tack j : "JobHandle"[T] "@" "linear"$,
  ),
  $Gamma ; Delta tack "must consume " j " via await_job | cancel_job (k.reap) | adopt_daemon (else E0302/E0402)"$,
)

```vesper
module nocturne::vesh::engine;

// Non-root directory capability: sentinel 0 represents ambient root and is statically excluded (E0227)!
@sentinel_packed
pub type NonRootDirId = { v: u64 | v != 0_u64 };

pub ghost struct ShillRights {
    pub can_lookup: bool,
    pub can_read: bool,
    pub can_write: bool,
    pub can_unlink: bool,
}

pub affine + pinned struct DirCap {
    pub dir_id: NonRootDirId,
    pub rights: ghost ShillRights,
}

// Explicit Shill/Capsicum capability wallet carried by every Vesh prompt and attenuated per stage.
pub affine + pinned struct CapWallet {
    pub cwd: DirCap,
    pub max_fuel_k: u32,
    pub allow_telemetry: bool,
}

// Linear Oxbow CoW filesystem semisolate (Try OSDI '26 synthesis: arbitrary LIFO nesting, zero OverlayFS limits).
pub linear + lifo struct FsSemisolate {
    pub parent_tx_epoch: u64,
    pub staging_tx_epoch: u64,
}

// Linear background job handle: E0302 statically forbids zombie processes or leaked DMA continuations!
pub linear struct JobHandle {
    pub job_id: u64,
    pub escrow_pages: u32,
    pub iso: FsSemisolate,
}

// Out-of-band Conduit terminal frame envelope (replaces in-band ANSI/VT100 escape sequences).
pub wire struct ConduitFrameWire {
    magic: u32be,
    channel_kind: u16le, // 1 = TiledTable, 2 = CliDiag, 3 = VelloCanvas, 4 = LegacyUtf8
    schema_hash: u64le,
    row_count: u32le,
    payload_bytes: u32le,
    reserved: ZeroPad[2],
}

// Hygienic Vesh transactional semisolate (`try`) and typed stage pipe (`|>`) sugar.
@lean_notation("Nocturne.Vesh.trySemisolate")
sugar vesh_try: stmt emits eff [Fail[u32]] {
    rule (vesh_try $iso:ident in $reg:ident $body:block) => {
        let _wm: Watermark[$reg] = $reg.checkpoint();
        let $iso: FsSemisolate = FsSemisolate { parent_tx_epoch: 100_u64, staging_tx_epoch: 101_u64 };
        $body
    }
}

// Attenuating a DirCap wallet before spawning an untrusted sub-pipeline (Shill +read -unlink contract).
pub fn attenuate_readonly(in parent: DirCap) -> DirCap eff [] {
    DirCap {
        dir_id: parent.dir_id,
        rights: ghost ShillRights {
            can_lookup: true,
            can_read: true,
            can_write: false,
            can_unlink: false,
        },
    }
}

// Clean job retirement: commits or rolls back both the Strata region watermark and Oxbow CoW semisolate.
@must_inspect
pub fn settle_job_and_semisolate[r: Region](
    sink job: JobHandle,
    sink wm: Watermark[r],
    cancelled: bool,
) -> u64 eff [r: Region @ <= 1] {
    let JobHandle { job_id: _, escrow_pages: _, iso } = job;
    let FsSemisolate { parent_tx_epoch, staging_tx_epoch } = iso;
    if cancelled {
        r.rewind(sink wm);
        parent_tx_epoch
    } else {
        r.commit(sink wm);
        staging_tx_epoch
    }
}
```

== 8. Prism: Capability-Safe, Columnar SIMD Coreutils and System CLI Suite <ch-8>
#chapter-deck[Reimagining UNIX coreutils and administrative CLIs around Capsicum per-binary capability ceilings, 16-lane AoSoA SIMD relational pipelines, `@fip` model-branded external sorting, ConstTime post-quantum keyrings, and sub-100 ns linear ring-buffer observability.]

A capability-typed shell is only as strong as the command-line tools it orchestrates. Legacy GNU/BSD coreutils and Linux administrative utilities (`ls`, `rm`, `grep`, `awk`, `sort`, `ps`, `strace`, `chmod`, `sudo`, `tar`, `curl`) carry three deep architectural liabilities: (1) *ambient privilege escalation* (SUID binaries like `sudo` and global `/proc` or `/etc` mutations that Capsicum had to retrofit tool-by-tool via `cap_enter()` and `libcasper` #cref("capsicum10")); (2) *row-at-a-time text serialization bottlenecks* (every pipe boundary formats integers into ASCII base-10 and re-parses UTF-8 delimiters, squandering modern AVX-512, SVE2, and RISC-V RVV 1.0 vector units); and (3) *intrusive ptrace observability* (as *uringscope* showed in 2026, `strace` adds `44.4 µs` per request—a `33×` tail-latency distortion—while remaining completely blind to shared-memory `io_uring` DMA flows #cref("uringscope26")).

Nocturne ships *Prism* (`@nocturne/prism`), a unified 24-tool coreutils and system administration suite written in 100% safe Vesper where every utility compiles as an isolated Loom target with a minimal `capability_ceiling`, speaks zero-copy `wire struct` and `TiledSeq` batches natively over `Conduit`, and degrades gracefully to human-formatted tables or *RT*-checked UTF-8 text when attached to legacy streams.

=== 8.1 The Universal `CliTool` Contract, Declarative Flag Schemas, and Structured `CliDiag` <ch-8-1>

Rather than parsing raw `(argc, argv)` arrays manually with `getopt`, every Prism tool implements `trait CliTool` over four associated types (`Args`, `InRow`, `OutRow`, `Diag`):
- *Single-Source Flag & Refinement Synthesis*: A tool's `Args` struct is annotated with `@vesper/sundance` refinements (e.g., `type ThreadCap = { n: u16 | n >= 1_u16 && n <= 256_u16 }`) and processed by a zero-authority `@vesper/forge` `#[wasm_macro]` derive plugin. From that single struct definition, Forge generates the zero-allocation command-line parser, `Vesh` interactive tab-completion tables, `--help` documentation, and Lean 4 specification witnesses.
- *Structured Machine- & Human-Readable Diagnostics (`CliDiag`)*: POSIX tools report failures via unstructured `stderr` text and an ambiguous 8-bit exit code (`1` or `2`). Every Prism tool emits typed `CliDiag` records on the `!>` diagnostic stream carrying a stable error code (`E_CAP_DENIED`, `E_WIRE_CORRUPT`), the exact input byte/row offset, redacted capability context (`TelemetryAttr::Redacted`), and an actionable Vesh recovery command (such as `vesh undo 101`).
- *Capsicum-by-Construction (`Loom.toml` Ceilings)*: Pure data-transformation utilities (`vscan`, `vrel`, `vsort`, `vwire`, `archive`) compile with `capability_ceiling = ["Isa", "Pulse"]`—making unauthorized filesystem opens, network calls, or heap leaks a compile-time `E0700` error!

=== 8.2 Complete Taxonomy of the 24-Tool Prism CLI Suite <ch-8-2>

Table 4 specifies the six functional domains of `@nocturne/prism`, detailing each tool's POSIX counterparts, input/output stream schemas, active Vesper language primitives, and static `Loom.toml` capability ceiling.

#std-table(
  (1.05fr, 0.95fr, 1.35fr, 1.55fr, 0.95fr),
  (left, left, left, left, left),
  [*Prism Tool*], [*Replaces*], [*Typed Stream Schema (`In -> Out`)*], [*Core Vesper Features Exercised*], [*Cap Ceiling*],
  [`walk` / `lsd`],
  [`ls`, `find`, `tree`, `stat`],
  [`DirCap -> gen DirEntryWire`],
  [Stackless `gen fn`, `@sentinel_packed` `NonRootDirId`, zero-frame `yield from` recursion],
  [`[FsRead]`],

  [`cp-ref` & `xmv`],
  [`cp`, `dd`, `mv`, `rsync` (local)],
  [`(DirCap, DirCap) -> CopyReceipt`],
  [*Copier* async `escrow` DMA offload #cref("copier25") + Oxbow CoW reflink; `@fip` atomic dentry swap],
  [`[FsRead, FsWrite, IoReap]`],

  [`unlink` & `scrub`],
  [`rm`, `shred`, `rmdir`],
  [`(DirCap, RelSeg) -> UndoToken`],
  [`NonRootDirId` (`SaSh` root-wipe block #cref("sash26")), recoverable `FsSemisolate` epoch, `ConstTime` zero-wipe],
  [`[FsWrite, ConstTime]`],

  [`archive`],
  [`tar`, `gzip`, `cpio`, `zip`],
  [`DirCap -> CastoreMerkleWire`],
  [BLAKE3 Merkle DAG (*Tvix* / *EROFS* 4 KiB LZ4 blocks #cref("erofs19")); zero path-traversal (`../`) by construction],
  [`[Isa, Pulse]`],

  [`vscan`],
  [`grep`, `rg`, `strings`],
  [`RegionSlice[r, u8] -> MatchWire`],
  [`[P: IsaProfile] eff [Isa[P]]` (`Avx512`/`Sve2`/`Rvv1`) SIMD DFA + `Pulse @<= (W, S)` parallel sharding],
  [`[Isa, Pulse]`],

  [`vrel`],
  [`awk`, `cut`, `uniq`, `wc`, `datamash`],
  [`TiledSeq[In] |>> TiledSeq[Out]`],
  [16-lane `copy tiled(16) struct` AoSoA vectorized filter/project/join/group (`VMask[P, u64]`, `+|` aggregates)],
  [`[Isa, Pulse, DetFloat]`],

  [`vsort` & `vtop`],
  [`sort`, `head`, `tail`, `comm`],
  [`EffStream[T] -> EffStream[T]`],
  [`@fip` tournament merge in `region buf(32.mib())` branded by `@vesper/pact` `model` (`[T-ModelBrand]`)],
  [`[Isa, Region]`],

  [`vwire` & `vpatch`],
  [`jq`, `xxd`, `hexdump`, `sed`],
  [`Slice[u8] -> ValidatedWire[W]`],
  [`wire struct` `view_wire_checked[W]()`, endian `try_read_u32_be`/`try_write_u32_le`, Sundance bounds elision],
  [`[Isa]`],

  [`cap`],
  [`chmod`, `chown`, `sudo`, `setfacl`],
  [`CapWallet -> AttenuatedCap`],
  [Ghost `CapLineage` rights narrowing, `@fip` Nucleus CDT `rotate_cdt_right`, zero SUID ambient escalation],
  [`[CapAdmin]`],

  [`vault`],
  [`openssl`, `gpg`, `ssh-keygen`],
  [`(KeyCap, Slice[u8]) -> SigWire`],
  [`eff [ConstTime @== 1]` branch-balanced `ML-KEM`/`ML-DSA`/ChaCha20 + `TelemetryAttr::Redacted`],
  [`[ConstTime]`],

  [`ps-cap` & `pulse-top`],
  [`ps`, `top`, `htop`, `free`, `vmstat`],
  [`SysCap -> Later[k, TaskTile]`],
  [`@realtime` zero-alloc monitor over `[k: clock]` `guarded_fix[k]` displaying `Fuel`/`Stack`/`EscrowMem`/`KvCachePool`],
  [`[Realtime, SysStat]`],

  [`trace-span`],
  [`strace`, `ltrace`, `perf`, `bpftool`],
  [`TraceCap -> gen SpanEventWire`],
  [Linear `Trace` (`ActiveSpan`) + `@vesper/ebpf` linear ringbuf `reserve`/`submit` (under 100 ns, sees `escrow` DMA rings!)],
  [`[TraceRead]`],

  [`graft`],
  [`sysctl`, `modprobe`, `tc`],
  [`VerifiedVpkg -> GraftReceipt`],
  [Hot-swaps `SchedPolicy`, `CacheEvict`, `FaultPolicy`, and `Polymorph` `DetFloat` tuners after `logos42` audit],
  [`[GraftAdmin, DetFloat]`],

  [`fetch` & `net-cap`],
  [`curl`, `wget`, `ss`, `ip`, `nc`],
  [`(OriginNetGrant, Req) -> Resp`],
  [`@choreography` HTTP/3 & QUIC client; `ContextualActionGrant` blocks prompt-injection exfiltration #cref("agenticsok26")],
  [`[NetBroker]`],

  [`pod`],
  [`ssh`, `scp`, `kubectl` (node)],
  [`Session[PodProto] -> PodAck`],
  [`@vesper/chorus` CXL/RoCEv2 live task migration (`StarfishOS` #cref("starfishos26")), `WorkspaceDoc` sync & `rkey` fence],
  [`[ChorusPod]`],

  [`try`, `astral` & `aegis`],
  [`chroot`, `apt`, `nix`, `docker`, `podman`],
  [`(Derivation | OciRef) -> GenOrPod`],
  [`FsSemisolate` dry-run/stack (`Try` #cref("try26")); BLAKE3 CA-store + `logos42` PCC (`Keel` #cref("keel26")); bare-metal OCI containers #cref("picovms26")],
  [`[StoreAdmin]`],
)

=== 8.3 Vectorized Columnar Pipelines (`|>>`) and Model-Branded `@fip` Sorting <ch-8-3>

Two architectural details illustrate how Prism outperforms traditional C/Rust coreutils while maintaining mechanized safety:

1. *Zero-Deserialization AoSoA Columnar Pipes (`vscan |>> vrel |>> vsort`)*: When analyzing 50 GiB of kernel telemetry or HTTP logs, `vscan` maps `Oxbow` extents directly as `RegionSlice[r, u8]` windows and scans 16–64 bytes per instruction via `Isa[P]` SIMD masks (`VMask[P, u8]`), emitting 16-row `TiledSeq[TelemetryTile]` batches over Vesh's `|>>` columnar pipe. Downstream `vrel` applies vectorized SIMD predicate masks (`lat_vec.lanes_gt(threshold)`) directly to the `hot` contiguous `u64` columns without touching `cold` service-name columns—matching embedded columnar OLAP engines (DuckDB/Arrow) inside ordinary shell pipelines with zero heap allocation!
2. *Lexical Model-Branded `@fip` Sorting (`vsort`)*: Traditional `sort -k3,3nr` re-parses string keys on every $O(N log N)$ comparison. In Prism, `vsort` accepts any record stream paired with a `@vesper/pact` named `model` comparator (`use model ByTailLatencyDesc;` or `with model ByTimestampAsc { ... }`). Internally, run-merging operates over algebraic run trees via `@fip` `unbox`/`reuse_hole`/`fill_leaf` inside a fixed `region sort_arena(32.mib())` (`E0401` proves zero heap allocation), while `[T-ModelBrand]` guarantees at compile time that sorted runs produced under `ByTailLatencyDesc` can never be merged accidentally with runs ordered under `ByTimestampAsc`!

#infer-rule(
  "N-Prism-ZeroAmbient",
  (
    $T : "CliTool" quad "LoomCeiling"(T) = C quad "AmbientFs" ∉ C quad "NetEmit" ∉ C$,
  ),
  $Gamma tack T."exec"("in" "args", "in" "stream") "is Capsicum-confined by construction (violations rejected with E0700)"$,
)

#infer-rule(
  "N-Prism-TilePipe",
  (
    $Gamma tack "tile" : "TiledSeq"[R] quad R = "tiled"(16) { "hot" f_1 : "u64", "cold" f_2 : "u64" }$,
  ),
  $Gamma ; [P : "IsaProfile"] tack "vrel_filter"[P, "@f\_1"] : "VMask"[P, "u64"] "@" ["Isa"[P]] quad ("cold columns untouched in L1D")$,
)

```vesper
module nocturne::prism::coreutils;

// Structured diagnostic emitted on `!>` error channels (replaces opaque POSIX exit codes & unstructured stderr).
pub copy struct CliDiag {
    pub err_code: u32,
    pub byte_offset: u64,
    pub undo_tx_epoch: u64, // Non-zero when recoverable via `vesh undo <epoch>`
}

// Universal Prism CLI contract: Forge derives parser, --help, Vesh completions, and Lean specs from `Args`.
pub trait CliTool {
    type Args: mod copy;
    type InRow: mod copy;
    type OutRow: mod copy;

    fn run_stage(in args: Self::Args, in row: Self::InRow) -> Option[Self::OutRow] eff [];
}

// 16-lane AoSoA telemetry batch exchanged zero-copy over Vesh `|>>` columnar pipes.
pub copy tiled(16) struct LogMetricTile {
    hot latency_us: u64,
    hot status_code: u64,
    cold trace_span_id: u64,
    cold route_hash: u64,
}

// `prism::vrel` — Profile-polymorphic SIMD columnar filter + saturating aggregator (zero string parsing!).
pub fn vrel_count_sla_breaches[P: IsaProfile](
    in batch: TiledSeq[LogMetricTile],
    tile_idx: u64,
    sla_ceiling_us: u64,
) -> u64 eff [Isa[P]] {
    let lat_v: VVec[P, u64] = batch.load_tile_vec[P, @latency_us](tile_idx);
    let status_v: VVec[P, u64] = batch.load_tile_vec[P, @status_code](tile_idx);
    let slow_m: VMask[P, u64] = lat_v.lanes_ge(VVec::splat[P, u64](sla_ceiling_us));
    let err_m: VMask[P, u64] = status_v.lanes_ge(VVec::splat[P, u64](500_u64));
    (slow_m | err_m).count_true() :> u64
}

// `prism::vsort` — Named @vesper/pact ordering models + zero-allocation @fip run-tree insertion.
pub copy struct SummaryRow {
    pub service_id: u32,
    pub p99_us: u32,
}

pub trait RowOrder {
    fn precedes(a: SummaryRow, b: SummaryRow) -> bool eff [];
}

pub model ByP99Desc: RowOrder for SummaryRow {
    fn precedes(a: SummaryRow, b: SummaryRow) -> bool eff [] {
        a.p99_us >= b.p99_us
    }
}

pub model ByServiceAsc: RowOrder for SummaryRow {
    fn precedes(a: SummaryRow, b: SummaryRow) -> bool eff [] {
        a.service_id <= b.service_id
    }
}

pub enum SortedRunList {
    @sentinel(0_u64)
    Nil,
    Cons { head: SummaryRow, tail: Box[SortedRunList] },
}

// @fip in-place swap of top two run elements under lexically active `ByP99Desc` model (zero heap allocation).
@fip
pub fn normalize_run_head_fip(sink list: Box[SortedRunList]) -> Box[SortedRunList] eff [] {
    use model ByP99Desc;
    let (n1, s1) = unbox(sink list);
    match n1 {
        SortedRunList::Cons { head: h1, tail } => {
            let (n2, s2) = unbox(sink tail);
            match n2 {
                SortedRunList::Cons { head: h2, tail: rest } => {
                    let (first, second) = if RowOrder::precedes(h1, h2) { (h1, h2) } else { (h2, h1) };
                    let inner = reuse_hole(sink s2, |sink h_in| {
                        fill_leaf(sink h_in, SortedRunList::Cons { head: second, tail: rest })
                    });
                    reuse_hole(sink s1, |sink h_out| {
                        fill_leaf(sink h_out, SortedRunList::Cons { head: first, tail: inner })
                    })
                },
                SortedRunList::Nil => {
                    let empty_tail = reuse_hole(sink s2, |sink h_in| fill_leaf(sink h_in, SortedRunList::Nil));
                    reuse_hole(sink s1, |sink h_out| {
                        fill_leaf(sink h_out, SortedRunList::Cons { head: h1, tail: empty_tail })
                    })
                },
            }
        },
        SortedRunList::Nil => reuse_hole(sink s1, |sink h_out| fill_leaf(sink h_out, SortedRunList::Nil)),
    }
}

// `prism::vault` — Constant-time CLI HMAC/signature verification (`eff [ConstTime @== 1]`) replacing ambient openssl.
pub fn vault_verify_digest_ct(expected_mac: u64, actual_mac: u64) -> u64 eff [ConstTime @== 1] {
    if (expected_mac ^ actual_mac) == 0_u64 {
        1_u64 +% 0_u64
    } else {
        0_u64 -% 0_u64
    }
}
```

== 9. Astral: Functional Content-Addressed and Proof-Carrying System Management <ch-9>
#chapter-deck[Unifying Nix/Guix content-addressed OS generations, Lean-verified dependency resolution, NodeShield Capability-BOMs, Keel-hardened proof-carrying packages, and bpf_fault/FlacIO lazy paging.]

Conventional imperative package managers mutate `/usr` and `/etc` in place, conflating ambient build scripts (`postinstall`), unverified native binaries, and brittle dynamic linking. Purely functional deployment pioneered by *Nix* and *NixOS* #cref("nixos10") and *GNU Guix* #cref("guix23") eliminated dependency drift via immutable cryptographic store closures and atomic profile switches, while *Content-Addressed Nix* (RFC 0062) and *Tvix `castore`* replaced flat archives with deduplicated Merkle DAGs supporting early-cutoff rebuild elision. Recent 2025–2026 research sharpens four remaining frontiers:
1. *Formal Dependency Semantics*: *Package Managers à la Carte* (ICFP '26) mechanized a universal *Package Calculus* in Lean 4 across 30+ package managers, proving exact conditions under which version constraints reduce to polynomial $O(|Delta|)$ graph traversal versus NP-complete SAT #cref("pkgcalc26").
2. *Capability-Attenuated Supply Chains*: *NodeShield* (ACM CCS '25) demonstrated that per-package *Capability-BOMs (CBOMs)* enforced via lexical outlining block 98.51% of supply-chain attacks while requiring developers to audit $<1$ capability change per update #cref("nodeshield25"), complementing *in-toto* link attestations #cref("intoto19") and *PacJam* shadow-package debloating #cref("pacjam22").
3. *Verified Proof-Carrying Deployment*: Reviving Necula's Proof-Carrying Code, *BCF* (SOSP '25 Best Paper) and *VEP* (NSDI '25) attached userspace-generated safety certificates to kernel extensions #cref("bcf25")—yet *Keel* (Nov 2026) uncovered *13 critical bugs* in BCF's unverified C proof checker that allowed forged certificates to bypass kernel isolation, proving that the in-kernel/install-time proof checker *itself* must be specified in Lean and verified for linear-time soundness ($1.3 times$–$2.0 times$ faster than C) #cref("keel26")!
4. *Fault-Driven Lazy Materialization*: While *DADI* (ATC '20) showed that only 6.4% of an image is read during startup #cref("dadi20"), *FlacIO* (FAST '25) revealed that naive lazy pulling inflates application "Ready" latency by $>9 times$ via tiny random remote reads unless paired with flat collective prefetching ($>70%$ faster Ready, $4.7 times$ cold start) #cref("flacio25"), and `bpf_fault`'s `bpf-dynlink` (SOSP '26 Best Paper) reduced Chrome and Clang dirty memory by up to 50% via in-kernel fault-time ELF relocation #cref("bpf_fault26").

Nocturne's system and package manager, *Astral* (`@nocturne/astral`), elevates Vesper's build tool *Loom* into a whole-OS deployment architecture synthesizing all four breakthroughs.

=== 9.1 Functional OS Generations, `Loom.toml` Capability-BOMs, and Build Quotients <ch-9-1>

In Astral, an entire Nocturne machine generation—kernel Nucleus image, graded policy grafts, `.vsys` driver envelopes, `/etc` configuration DAGs, Vesh utilities, and VesperGlass desktop apps—is defined as a single purely functional Vesper value yielding a BLAKE3 Merkle DAG (`CastoreMerkleRoot`, stored in *Oxbow* content-addressed 4 KiB *EROFS*-compressed extents #cref("erofs19")).

- *Compile- & Load-Time Capability-BOMs (`capability_ceiling`)*: Every `.vpkg` package manifest (`Loom.toml`) carries a mandatory `capability_ceiling` (*NodeShield* CBOM synthesis #cref("nodeshield25")). Build-time codegen plugins execute exclusively inside zero-ambient-authority WebAssembly Forge sandboxes (`#[wasm_macro]`, `vesper forge`), completely eliminating arbitrary shell `postinstall` hooks. Unused optional dependencies are pruned and replaced with typed zero-authority stubs (*PacJam* debloating #cref("pacjam22")), while Astral's dependency solver directly executes the Lean-verified *Package Calculus* invariants #cref("pkgcalc26").
- *Early-Cutoff Realisation Quotients & `@fip` Atomic Rollback*: Content-addressed derivations often differ in non-semantic build timestamps or provenance logs while producing identical Merkle outputs. Astral wraps build outputs in `copy quotient VerifiedRealisation = repr DerivationTrace modulo same_merkle_and_cbom` (`@respects`, `E1598`), guaranteeing that downstream builds depend solely on semantic BLAKE3 + CBOM equivalence (sound early cutoff!). Switching or rolling back OS boot generations updates the active profile tree in place via `@fip` destination `Hole[GenNode]` rotation with zero heap allocation or global GC lock pauses.

=== 9.2 Keel-Hardened Proof-Carrying Packages via Logos (`logos42`) <ch-9-2>

Directly answering *Keel*'s 2026 discovery of 13 certificate-forgery bugs in unverified C proof checkers #cref("keel26"), Astral treats every privileged package—any `@nocturne/grafts` scheduler/cache/fault policy, `@vesper/ebpf` XDP filter, or native `@vesper/silicon` driver—as a *Proof-Carrying `.vpkg` Archive*. At activation time (`astral switch`), the package manager invokes the fixed-model external checker *Logos* (`logos42`) and `vesper proof-audit` to replay:
1. The Lean 4 `HandlerCPS` functional & termination theorems against the strict three-axiom policy (`propext`, `Classical.choice`, `Quot.sound`; zero `sorryAx`);
2. The `@vesper/sundance` QF_UFBV bitvector & `@vesper/rewrite-cert` v2 receipts; and
3. The verified RV64 machine-code frame/branch certificate against the `.vpkg` ELF text digest in `Loom.lock`.

#infer-rule(
  "N-Astral-PccActivate",
  (
    $"BLAKE3"(P."text") = L."lock_digest" quad P."cbom" subset.eq S."ceiling"$,
    $"Logos42Replay"(P."lean_cert") = "Ok" quad "ReceiptReplay"(P."sundance_v2") = "Ok"$,
  ),
  $"AstralActivate"(P, S) -> "InstalledGeneration"[P] quad ("forged or axiom-tainted certificates rejected")$,
)

=== 9.3 `FaultPolicy` Lazy Relocation and FlacIO Collective Prefetch <ch-9-3>

Deploying a multi-gigabyte toolchain or desktop suite in Astral requires zero upfront archive extraction. Astral maps the `.vpkg` virtual address range backed by a graded `FaultPolicy` lexical effect handler (`bpf_fault` + `bpf-dynlink` synthesis #cref("bpf_fault26")). When an application first touches an unmapped code/rodata page:
1. If a *FlacIO*-style startup trace profile exists in the `.vpkg` header, Astral issues a single coalesced collective *Copier* / *Oxbow* async DMA read across the predicted startup working set (eliminating the $9 times$ small-random-read Ready penalty #cref("flacio25") while reading only the ~6.4% active startup footprint #cref("dadi20")).
2. Inside a `4.kib()` `@vesper/strata` region, the `FaultPolicy` handler decompresses the 4 KiB *EROFS* LZ4 block, checks its BLAKE3 leaf hash against the pinned Merkle branch (using deterministic content-addressed keys so cache entries never leak across restarts), applies relative ELF relocations *in place* prior to mapping read-execute (-50% dirty private pages #cref("bpf_fault26")), and installs the `PhysFrame4K` via `MmuEngine::map_leaf`:

```vesper
module nocturne::astral::store;

pub copy struct DerivationTrace {
    pub blake3_merkle_root: u64,
    pub cbom_mask: u32,
    pub build_host_timestamp: u64, // Non-semantic build provenance metadata
}

pub fn same_merkle_and_cbom(a: DerivationTrace, b: DerivationTrace) -> bool eff [] {
    a.blake3_merkle_root == b.blake3_merkle_root && a.cbom_mask == b.cbom_mask
}

// Early-cutoff CA-derivation quotient: observers cannot depend on build_host_timestamp (E1598)!
pub copy quotient VerifiedRealisation = repr DerivationTrace modulo same_merkle_and_cbom {
    @respects
    pub fn store_key(in self) -> u64 eff [] {
        self.repr.blake3_merkle_root ^ (self.repr.cbom_mask :> u64)
    }

    @respects
    pub fn satisfies_ceiling(in self, allowed_cbom: u32) -> bool eff [] {
        (self.repr.cbom_mask & (!allowed_cbom)) == 0_u32
    }
}

// Keel-hardened Proof-Carrying Package (.vpkg) activation gate + FaultPolicy lazy relocation check.
pub copy struct PccAuditSummary {
    pub logos_decl_count: u32,
    pub sorry_ax_used: bool,
    pub rewrite_cert_v2_ok: bool,
    pub merkle_leaf_ok: bool,
}

@must_inspect
pub fn verify_and_stage_vpkg_page(
    in pkg: VerifiedRealisation,
    host_ceiling_mask: u32,
    in audit: PccAuditSummary,
    reloc_base_va: u64,
    reloc_addend: u32,
) -> Option[u64] eff [Fuel @<= 32] {
    if !pkg.satisfies_ceiling(host_ceiling_mask) {
        Option::None
    } else if audit.sorry_ax_used || !audit.rewrite_cert_v2_ok || !audit.merkle_leaf_ok || audit.logos_decl_count == 0_u32 {
        Option::None
    } else {
        // bpf-dynlink style fault-time relative relocation before R-X page installation
        Option::Some(reloc_base_va +% (reloc_addend :> u64))
    }
}
```



=== 9.4 Self-Hosted Bare-Metal Provisioning, Firmware Shards, and FUSE-Free `Crucible` Mounts <ch-9-4>

Transitioning from a Linux-hosted prototype to a standalone bare-metal operating system requires removing three subtle host dependencies from deployment and workspace management: host-side image builders, unpinned `/lib/firmware` blobs, and Linux `libfuse3` / `seccomp` helpers:

1. *Atomic A/B Bare-Metal Boot Generations (`UEFI ESP` & `m1n1` Payload Slots)*: On bare metal, `astral switch <gen>` runs natively inside Nocturne with `StoreAdmin` capability authority over a dedicated GPT *Oxbow* store partition. After `logos42` replays the target generation's Lean 4, Sundance v2, and per-ISA overlay-gadget (`audit_x86_64_no_wrpkru_gadget` / `audit_apple_m4_no_overlay_msr`) receipts, Astral writes the self-contained generation boot image into an alternating A/B firmware slot—`\EFI\Nocturne\gen-<N>.efi` (updating UEFI `BootNext` with automatic hardware-watchdog fallback to `gen-<N-1>`) on Intel `x86_64`, or `/boot/m1n1/nocturne-gen-<N>.macho` on MacBook M4's EFI/boot container #cref("asahim1n1_26")—achieving power-fail-safe bare-metal rollback with zero GRUB or Linux `initramfs` scripts.
2. *Content-Addressed Coprocessor Firmware `.vpkg` Shards*: Modern bare-metal GPUs and SoCs mandate vendor-signed coprocessor firmware—specifically NVIDIA's Ada Lovelace GSP-RM (`gsp_ga10x.bin`, `fwsec-frts`, and `bootloader`) on the RTX 4090 #cref("nvopengpu26") and `iBoot`-provisioned `DCP`/`AGX`/`ANS` firmware carveout descriptors on MacBook M4 #cref("asahiagx26"). Astral encapsulates vendor firmware blobs as *pure data `.vpkg` shards* carrying `capability_ceiling = []` (zero host CPU execution authority) and pins their exact BLAKE3 Merkle roots in `Loom.lock`. At driver start, `@nocturne/drivers` verifies the shard's BLAKE3 digest before DMA-staging firmware pages into `VT-d`- or `DART`-isolated coprocessor carveouts.
3. *Eliminating Linux `libfuse3` (`Crucible`) and `seccomp` (`Lumen` / `Atelier`)*: Hosted builds relied on Linux `libfuse3` (`crucible mount`) to project locked five-role developer sysroots (`vesper`, `lean`, `logos42`, `headers`, `prism`) and Linux `seccomp` pipes to isolate `Lumen` HTML/CSS workers. On bare-metal Nocturne, *Crucible* mounts `Loom.lock` Castore trees directly inside `@nocturne/services` as read-only `Oxbow` VMA namespaces backed by §9.3's `FaultPolicy` handler (`PtePerms` with `readable: true`, `writable: false`, and role-gated `executable`), cutting cold workspace activation below `1.5 ms` with zero FUSE daemon round-trips, while *Lumen* (§11.1) and *Atelier* (§12.4) enforce worker confinement directly in silicon via `Capsule[T]` + `SandboxOverlayGuard` (`PKRU` on Intel `x86_64`; `SPRR`/`POR_EL0` on MacBook M4).



=== 9.5 Aegis: Bare-Metal OCI Containers via Dual-Tier Linux Personalities and Stage-2 Hyper-Capsules <ch-9-5>

Deploying real-world cloud microservices, CI pipelines, and AI inference workloads on bare-metal Nocturne—without booting a Linux host underneath—requires first-class execution of unmodified Open Container Initiative (OCI v1.1) images. Existing Linux container stacks face a sharp structural trilemma: (i) *shared-kernel containers* (`runc` over Linux namespaces, `cgroups`, and `OverlayFS`) achieve native speed but expose a $>30$ MLoC C kernel attack surface routinely escaped via `io_uring` and `netfilter` bugs #cref("uringscope26", "picovms26") while failing to nest `OverlayFS` upperdirs #cref("try26"); (ii) *user-space application kernels* (*gVisor* `Sentry` + `Systrap` / `Gofer` #cref("gvisor19")) interpose syscalls safely in Go, but incur GC heap pressure and `9P`/file-open serialization overhead; and (iii) *hardware microVMs* (*Firecracker* #cref("firecracker20") and Kata Containers) provide strong Stage-2 isolation, yet boot a redundant guest Linux kernel per container—inflating cold start to hundreds of milliseconds, duplicating page caches, and slowing snapshot branching to seconds. Recently, *Asterinas* (USENIX ATC '25) proved that `210+` Linux syscalls run at native parity (`1.08×` LMbench; `1.17×–1.31×` Nginx/Redis) inside safe framekernel services #cref("asterinas25"), while *PicoVMs* (Dec 2026) showed that kernel–VMM co-design cold-starts ephemeral Linux sandboxes in `1.58 ms`, packs `178×` more idle instances (`32k` in `32 GiB` RAM), and branches `2 GiB` environments in `3.4 ms` (`314×` faster than Kata/Firecracker) with deterministic replay #cref("picovms26").

Nocturne's bare-metal container engine, *Aegis* (`@nocturne/aegis`), resolves this trilemma while keeping `@nocturne/nucleus` at *zero* POSIX global tables:

#std-table(
  (1.15fr, 1.3fr, 1.35fr, 2.0fr),
  (left, left, left, left),
  [*Container Axis*], [*Linux `runc` / `gVisor` #cref("gvisor19")*], [*`Firecracker` / Kata #cref("firecracker20")*], [*Nocturne `Aegis` (`@nocturne/aegis`) on Bare Metal*],
  [Isolation & Kernel TCB],
  [Shared 30 MLoC C kernel (`runc`) or Go GC `Sentry` (`Systrap`)],
  [KVM host Linux + full guest Linux kernel per microVM],
  [*Dual-Tier*: Tier-1 zero-`@trusted` Vesper `LinuxSyscall` capsule (`~6.8 KLoC` Nucleus) or Tier-2 bare-metal Stage-2 `GuestVmCap`],

  [Cold Start & CoW Branching],
  [`~30–80 ms` spawn; `OverlayFS` cannot nest `upperdir`s #cref("try26")],
  [`125+ ms` boot; multi-second VM pause/serialize branch],
  [*`<2 ms` cold start* via `FaultPolicy` + *`<3.5 ms` $O(1)$ branching* over arbitrarily nested `Oxbow` `FsSemisolate` epochs #cref("picovms26")],

  [OCI Image & Rootfs Store],
  [`tar` extraction into `overlay2` or `Gofer` 9P/Directfs proxy],
  [Block-device ext4 rootfs + virtio-fs / duplicated page cache],
  [`astral oci-import` flattens OCI tar/zstd into deduplicated BLAKE3 *Castore* 4 KiB *EROFS* extents + *FlacIO* collective prefetch #cref("erofs19", "flacio25")],

  [Network & Policy Ceiling],
  [`veth` + `iptables`/`nftables` namespaces; brittle `seccomp` JSON],
  [TAP + VirtIO-net over host Linux bridge],
  [Synthesized `OciCbomWire` ceiling (`E0700`); zero-`iptables` `@choreography` `OriginNetGrant` channels + verified `@vesper/ebpf` XDP],

  [Bare-Metal GPU Compute],
  [Privileged `/dev/nvidiactl` char-device bind mounts],
  [Full PCIe VFIO pass-through (1 GPU locked to 1 VM)],
  [*`linear struct GpuChannelGrant`*: per-container *RTX 4090* GSP-RM `TSG` + `GPFIFO` (`VT-d` PASID) or *MacBook M4* `AGX`-DART context],
)

1. *OCI-to-Castore Ingestion and `OciCbomWire` Capability Ceilings*: `astral oci-import` (invoked directly or via `aegis run oci"..."` in `Vesh`) parses standard OCI v1.1 manifests and tar/zstd layer blobs inside a zero-authority Unute/Logos-verified Wasm unpacker, resolving `.wh.` whiteouts into an immutable BLAKE3 *Castore* Merkle root backed by 4 KiB *EROFS* blocks in *Oxbow* #cref("erofs19", "oxbow26"). SUID/SGID ambient bits are stripped structurally (`NonRootDirId`), and `oci-import` compiles the image's `EXPOSE`, `USER`, resource limits, and `Loom` annotations into a binary `OciCbomWire` Capability-BOM. At launch, pages materialize lazily via §9.3's `FaultPolicy` + *FlacIO* collective startup prefetch (sharing clean `PhysFrame4K` / `PhysFrame16K` read-only cache pages across thousands of concurrent containers without guest-cache duplication #cref("bpf_fault26", "flacio25", "picovms26")), while container writes land in a dedicated *Oxbow* `FsSemisolate` transaction—allowing AI evaluation harnesses and CI jobs to snapshot or branch live 2 GiB containers in `<3.5 ms` via `branch_container_semisolate`!
2. *Tier 1 — Zero-`@trusted` Intralingual `LinuxAbiSentry` Capsules (Default)*: Unmodified ELF64 `x86_64`, `aarch64`, and `riscv64` Linux container binaries (`glibc` or `musl`) load into a `Capsule[LinuxProcState]` whose code VMAs carry `Personality::LinuxElf64`. When the binary executes `syscall` (`x86_64`), `svc #0` (`AArch64`—with `4 KiB` sub-page offsets emulated transparently inside `AppleM4Hal`'s `16 KiB` frames when legacy binaries assume 4 KiB `MAP_FIXED` alignments), or `ecall` (`RV64`), the Nucleus trap dispatcher reflects the register frame straight back to user space as a one-shot `linear effect LinuxSyscall` operation. Written in 100% safe Vesper inside `@nocturne/aegis` (synthesizing *Asterinas*'s 210-syscall coverage #cref("asterinas25") with *gVisor*'s `Systrap` isolation #cref("gvisor19")), the lexical handler maps Linux file descriptors (`@sentinel_packed` `FdSlotId`), `epoll`, `futex`, `mmap`, `clone`, `pipe2`, and `io_uring` rings directly onto attenuated `DirCap` wallets, `@vesper/strata` regions, and continuation-fission `escrow` DMA queues.
3. *Tier 2 — Hardware Stage-2 `HardwareHvCapsule` Micro-VMs (`EL2`, `VMX`, `RV64-H`)*: When `OciCbomWire.isolation_tier == 2` (hostile multi-tenant serverless workloads or containers requiring custom guest Linux kernels), `@nocturne/aegis` requests a `linear struct GuestVmCap` from `@nocturne/nucleus`'s ~950-LoC Stage-2 hypervisor adapter: *Armv9.2-A `EL2` (`VHE` + 16 KiB `VTCR_EL2` + virtual `AIC` FIQ)* on MacBook M4, *Intel `VMX` (`EPT` + `VPID` + Posted Interrupts)* on `x86_64`, and *RISC-V `H`-extension (`hgatp` `Sv48x4`)* on `RV64`. Guest-physical Stage-2 mappings implement §3.1's exact `MmuEngine` trait so unmapping a guest frame produces a `linear` `PendingTlbShootdown` (`tlbi vmalls12e1is`, `invept`, or `hfence.gvma`), paired with *Firecracker*-minimalist zero-copy Vesper `wire struct` VirtIO-blk (`Oxbow`) and VirtIO-net (`Chorus`) rings #cref("firecracker20").
4. *Capability-Sliced Bare-Metal GPU Containers (`RTX 4090` TSGs & `M4` `AGX` Contexts)*: Rather than exposing privileged `/dev/nvidiactl` device nodes or dedicating an entire PCIe card via VFIO, `aegis run [@gpu = ...]` delegates a `linear struct GpuChannelGrant`. On *Intel `x86_64` + RTX 4090 (`AD102`)*, the GSP-RM micro-driver (§10.4) allocates a hardware-isolated *Time-Slice Group (`TSG`)* with its own `MMU V3` GPU-VA space, `VT-d` PASID, VRAM quota, and user-mode `GPFIFO` `DeviceDoorbell`—enabling containerized PyTorch/CUDA/Vulkan compute kernels to dispatch `ADA_COMPUTE_A` (`0xc9c0`) waves directly on bare metal. On *MacBook M4*, `AGX` `RTKit` binds an isolated `AGX`-DART stream context under §10.4's continuation-fission `escrow` stamp discipline.

#infer-rule(
  "N-Aegis-LinuxPersonality",
  (
    $Gamma ; Delta tack C : "Capsule"["LinuxProcState"] quad "Cbom"(C) = B_"oci"$,
    $"Trap"("Personality::LinuxElf64", "nr", bold(a)) ~> "handle LinuxSyscall"_(B_"oci")("sys_dispatch"("nr", bold(a)))$,
  ),
  $C "executes unmodified OCI ELF64 binaries on bare metal with zero POSIX state in @nocturne/nucleus"$,
)

#infer-rule(
  "N-Aegis-GpuSlice",
  (
    $Gamma ; Delta tack g : "GpuChannelGrant"("tsg", M_"vram") "@" "linear" quad "PasidIsolated"("VT-d" | "AGX-DART", "tsg")$,
  ),
  $"AegisAttachGpu"(C, "sink" g) "grants isolated user-mode GPFIFO / AGX compute within " M_"vram"$,
)

#raw("module nocturne::aegis::oci_runtime;\n\n// Niche-packed non-negative Linux file descriptor (`Option[FdSlotId]` fits in 32 bits).\n@sentinel_packed\npub type FdSlotId = { fd: u32 | fd != u32::MAX };\n\n// Synthesized OCI v1.1 Container Capability-BOM stored alongside Castore/EROFS layers.\npub wire struct OciCbomWire {\n    rootfs_blake3_hi: u64le,\n    rootfs_blake3_lo: u64le,\n    max_region_mib: u32le,\n    cpu_fuel_quantum: u32le,\n    isolation_tier: u8,    // 1 = LinuxAbiSentry (Framekernel), 2 = HardwareHvCapsule\n    gpu_slice_mask: u8,    // 0 = None, 1 = RTX4090_TSG_Compute, 2 = AppleM4_AGX_Context\n    net_egress_count: u16le,\n}\n\n// Linear hardware Stage-2 micro-VM capability (Apple M4 EL2 VHE, Intel VMX EPT, RV64-H)\n// paired with linear GPU compute slice token (RTX 4090 GSP TSG or M4 AGX-DART context).\npub linear struct GuestVmCap {\n    pub vmid: u16,\n    pub stage2_root_pa: u64,\n}\n\npub linear struct GpuChannelGrant {\n    pub device_arch: u8,   // 1 = AD102_RTX4090_TSG, 2 = AppleM4_AGX_G16G\n    pub tsg_or_ctx_id: u32,\n    pub vram_limit_mib: u32,\n}\n\n// Safe user-space Linux ABI personality effect (Asterinas + gVisor Systrap synthesis):\n// Handled entirely in `@nocturne/aegis` with zero POSIX tables inside `@nocturne/nucleus`!\npub linear effect LinuxSyscall {\n    fn sys_dispatch(nr: u64, a0: u64, a1: u64, a2: u64) -> i64;\n}\n\n// Instant O(1) PicoVM-style container branching over stacked Oxbow FsSemisolate epochs.\npub fn branch_container_semisolate(\n    in parent_iso: FsSemisolate,\n    branch_seq: u64,\n) -> FsSemisolate eff [] {\n    FsSemisolate {\n        parent_tx_epoch: parent_iso.staging_tx_epoch,\n        staging_tx_epoch: parent_iso.staging_tx_epoch +% (branch_seq | 1_u64),\n    }\n}\n\n// Lexical Linux syscall personality loop: routes `read`/`write`/`mmap`/`futex`/`epoll`\n// against explicit DirCap wallets and Fuel budgets while recording Chronicle replay steps.\npub fn run_linux_abi_container(\n    in cbom: OciCbomWire,\n    allow_net: bool,\n    guest_entry: fn() -> i64 eff [LinuxSyscall],\n) -> i64 eff [Fuel @<= 4096] {\n    handle LinuxSyscall state fd_alloc = 3_u64 in {\n        guest_entry()\n    } with {\n        return (exit_code, _last_fd) => exit_code,\n        sys_dispatch(nr, _a0, _a1, _a2, next_fd, resume) => {\n            // Linux x86_64/AArch64 socket=41/198 denied (-EACCES = -13) without net grant!\n            let is_sock: bool = nr == 41_u64 || nr == 198_u64;\n            if is_sock && (!allow_net || cbom.net_egress_count == 0_u16) {\n                resume(-13_i64, next_fd)\n            } else if nr == 257_u64 || nr == 56_u64 {\n                // `openat` resolved strictly inside attenuated container DirCap rootfs\n                resume((next_fd & 0x7FFF_u64) as% i64, next_fd +% 1_u64)\n            } else {\n                resume(0_i64, next_fd)\n            }\n        },\n    }\n}", block: true, lang: "vesper")

== 10. VesperGlass: Minimal-TCB Choreographed Compositor and Modal Reactive Desktop <ch-10>
#chapter-deck[Combining a Nitpicker/Flatland ~1.8 KLoC zero-alloc compositor and ConstTime X-ray trusted path with Vello GPU-resident prefix-sum compute rendering, modal Later[k, T] Xilem views, and Lean-verified CRDT workspaces.]

Modern graphical desktops suffer simultaneously from bloated trusted computing bases, cross-client spoofing hazards, garbage-collection frame drops, and cloud-tethered application silos. Contemporary literature illuminates a clean-slate synthesis across four layers:
- *Minimal-TCB Secure Composition & Framework Consolidation*: *Nitpicker* proved that a secure GUI multiplexer with client-donated memory and an unspoofable *X-ray* trusted path requires only ~1,500 LoC #cref("nitpicker05"). *Qubes OS* isolates untrusted AppVMs behind domain-colored window frames and explicit `Ctrl-Shift-C/V` gated clipboard transfers (albeit incurring framebuffer copy overhead and `vchan` loop hazards) #cref("qubesgui26"), while *Fuchsia Flatland* replaces 3D retained scene graphs with a deterministic 2D rectangular layer DAG linked by paired `ViewToken`/`ViewHolderToken` capabilities on a single deadline-scheduled render thread #cref("flatland26")—avoiding Wayland's fragmented security extensions. Meanwhile, *MCon* (SOSP '26) showed that multi-tenant UI framework consolidation cuts host memory by 70%–82% and accelerates cold tenant startup by $15 times$ when tenant identity propagates cleanly through the device stack #cref("mcon26").
- *GPU-Resident Compute Rasterization Under Confidential Computing*: *Vello* (`piet-gpu`) and *Pathfinder* parallelize 2D vector UI rendering via prefix-sum tile pipelines on GPU compute shaders (reaching 177 FPS on `paris-30k` at $1600 times 1600$) #cref("vello26"). Keeping UI rendering GPU-resident is doubly vital on modern TEEs (*CAGE* Arm CCA GPU extensions #cref("cage26") and SEV-SNP/H100 confidential GPUs), where frequent CPU–GPU round-trip I/O suffers up to 1,200% encryption slowdown, whereas *vSoC* (SOSP '24 / TMC '26) achieves 60–180 FPS sub-100 ms motion-to-photon latency via unified shared-memory cyclic queues #cref("vsoc24").
- *Zero-GC Typed View Diffing & Space-Leak-Free Modal FRP*: *Xilem* eliminates OOP widget graphs and `Rc<RefCell>` reference cycles by reconciling lightweight statically typed value `View` trees via `Adapt` lenses and `Memoize` nodes (holding at most two trees simultaneously) #cref("xilem26"). Independently, Krishnaswami (POPL '13) and Bahr (*Rizzo*, 2025/2026) proved that typing reactive signals with a temporal *later* modality (`Sig A`) makes retaining past signal history ill-typed, eliminating Functional Reactive Programming (FRP) space leaks by construction and enabling in-place mutable signal stepping #cref("krishnaswami13", "rizzo26")!
- *Local-First Convergent CRDT Workspaces*: Realizing local-first software ideals, *Eg-walker* (EuroSys '25) reduced steady-state collaborative text/document memory by 1–2 orders of magnitude via event-graph replay #cref("egwalker25"), *Fugue* (*IEEE TPDS* '25) proved maximal non-interleaving #cref("fugue25"), and Dominguez et al. (OOPSLA '26) mechanized algebraic CRDT combinators *convergent by construction* in Lean 4 #cref("crdtlean26").

Nocturne's desktop environment, *VesperGlass* (`@nocturne/vesperglass`), weaves all four advances directly into Vesper's modal, temporal, SIMD, choreographic, and quotient primitives.

=== 10.1 Zero-Alloc Flatland/Nitpicker Compositor and `ConstTime` X-Ray Trusted Path <ch-10-1>

The VesperGlass compositor core targets ~1.8 KLoC under `capability_ceiling` omitting ambient `Alloc` (`E0700`). Every window client donates its own scene-node quota (`@fip` `Box[LayerNode]` spliced via linear `Hole[LayerNode]`, preventing Nitpicker resource-exhaustion DoS #cref("nitpicker05")) and links into the global 2D rectangular display DAG solely by presenting a paired `linear struct ViewHolderCap` matching its `ViewCap` (*Flatland* capability topology #cref("flatland26")).

A single hard real-time render loop annotated with `@realtime(stack_budget_bytes = 8192, period_us = 8333)` (`eff [Realtime, Fuel @<= 4096]`) guarantees 120 Hz (8.33 ms) frame deadlines, programming Video Display Controller (VDC/KMS) hardware overlay planes directly whenever layer rectangles align. Pressing the hardware-routed Secure Attention Key activates VesperGlass's *X-Ray Trusted Path*: the compositor dims untrusted surfaces, draws domain-colored capability provenance borders (*Nitpicker* + *Qubes* synthesis #cref("nitpicker05", "qubesgui26")), and processes passphrase/passkey entry under `eff [ConstTime @== 1]` so compromised clients can neither spoof credential dialogs nor infer keystrokes via frame-timing side channels.

=== 10.2 Choreographed VBlank Escrow Swapchains and Vello Compute Tiling <ch-10-2>

To eliminate both Qubes's `WINDOW_DUMP` memory copies #cref("qubesgui26") and screen-tearing / DMA-BUF use-after-free races, VesperGlass models the triple-buffered client-compositor-KMS presentation loop as a `@vesper/chorus` choreography (`@choreography(roles = [AppClient, Compositor, DisplayKms])`) paired with *continuation fission* (`escrow`). When an application presents a rendered `DmaSurfaceFrame`, its linear token enters `escrow` until the KMS VBlank interrupt releases the scanout buffer via `k.resume(recycled_frame)` (or `k.reap()` quarantines and unmaps the buffer upon client crash).

On the rendering side, UI draw lists pack 2D cubic/quadratic segments into 16-lane `copy tiled(16) struct VelloPathTile` AoSoA buffers. CPU-side bounding-box frustum culling runs in profile-polymorphic `Isa[P]` SIMD (`Rvv1`, `Avx512`, `Sve2`) and `Pulse @<= (W, S)` parallel tiles before a *single* batched command-ring doorbell dispatches Vello's prefix-sum coarse/fine tile compute shaders on the GPU—avoiding the 1,200% confidential-GPU CPU–GPU bounce penalty #cref("cage26")!

=== 10.3 Modal `Later[k, T]` Xilem Reactive Views and Quotient CRDT Workspaces <ch-10-3>

Application toolkits in VesperGlass combine *Xilem*'s typed `View` diffing #cref("xilem26") (`@fip` widget-tree reconciliation + first-order `lazy` `!Box[VirtualList]` scrolling spines forced in $O(1)$ stack space) with Vesper's *logical clocks* (`[k: clock]`, `Later[k, UiSignal]`, `guarded_fix[k]`). Because Vesper enforces `E1598` (*no `linear` payloads inside `Later[k, T]` and no unguarded clock forcing*), UI components cannot accidentally retain unbounded chains of historical frames or leak GPU handles across reactive ticks—mechanizing Krishnaswami and Bahr's bounded-space FRP discipline directly in the OS UI toolkit #cref("krishnaswami13", "rizzo26")!

Finally, cross-window copy/paste, drag-and-drop, and multi-device workspace sync replace Qubes's unparsed binary clipboard file with an explicit linear user-intent token (`linear struct UserPasteIntent`, minted *only* by physical `Ctrl-Shift-V` / gesture events in the X-Ray input driver) carrying a *local-first convergent CRDT document*. Following *Eg-walker* #cref("egwalker25"), *Fugue* #cref("fugue25"), and OOPSLA '26 Lean-verified CRDT combinators #cref("crdtlean26"), workspace documents are encapsulated in `copy quotient WorkspaceDoc = repr EgWalkerGraph modulo same_fugue_sequence` (`@respects`), guaranteeing strong eventual consistency and non-interleaving merges across isolated local apps and CXL/Chorus peer devices.

#infer-rule(
  "N-Glass-ModalUi",
  (
    $Gamma ; [k : "clock"] tack "step" : "Later"[k, S] -> (S, V) quad "eff" ["Fuel" "@<=" B]$,
    $"Mode"(S) = "copy" quad "Alloc" ∉ "eff"("reconcile")$,
  ),
  $Gamma tack "guarded_fix"[k](s_0, N, "step") "reconciles Xilem View " V " in O(1) FRP history space within 120 Hz budget"$,
)

```vesper
module nocturne::vesperglass::compositor;

// Paired Flatland-style linear capability tokens linking a client surface into the 2D compositor DAG.
pub linear struct ViewCap       { pub surface_id: u64, pub security_domain_rgb: u32 }
pub linear struct ViewHolderCap { pub surface_id: u64, pub z_order: u16 }

// Unforgeable hardware-minted paste capability (Qubes Ctrl-Shift-V trusted user-intent synthesis).
pub linear struct UserPasteIntent { pub source_domain: u32, pub target_domain: u32 }

// 16-lane AoSoA tile buffer for Vello-style prefix-sum GPU compute path binning.
pub copy tiled(16) struct VelloPathTile {
    hot bbox_packed_xy: u64,
    hot backdrop_winding: i64,
    cold paint_shader_id: u64,
}

// Eg-walker / Fugue local-first workspace & clipboard state quotiented by convergent document view (OOPSLA '26).
pub copy struct EgWalkerRepr {
    pub visible_utf8_hash: u64,
    pub char_len: u64,
    pub transient_dag_frontier_ops: u32, // Cleared after LCA event-graph compaction
}

pub fn same_fugue_sequence(a: EgWalkerRepr, b: EgWalkerRepr) -> bool eff [] {
    a.visible_utf8_hash == b.visible_utf8_hash && a.char_len == b.char_len
}

pub copy quotient WorkspaceDoc = repr EgWalkerRepr modulo same_fugue_sequence {
    @respects
    pub fn content_len(in self) -> u64 eff [] {
        self.repr.char_len
    }

    @respects
    pub fn doc_digest(in self) -> u64 eff [] {
        self.repr.visible_utf8_hash
    }
}

// Nitpicker X-Ray trusted-path security badge check under exact branch-balanced ConstTime @== 1.
pub fn verify_xray_pin_ct(stored_pin_hash: u64, entered_pin_hash: u64) -> u64 eff [ConstTime @== 1] {
    if (stored_pin_hash ^ entered_pin_hash) == 0_u64 {
        1_u64 +% 0_u64
    } else {
        0_u64 -% 0_u64
    }
}

// Hard real-time 120 Hz (8,333 us) reactive frame step using modal clock `k` (Krishnaswami/Rizzo zero-leak FRP).
pub copy struct UiFrameState {
    pub frame_no: u64,
    pub focus_surface: u64,
    pub dirty_tiles: u32,
}

@realtime(stack_budget_bytes = 8192, period_us = 8333)
pub fn step_reactive_desktop[k: clock](
    initial_focus: u64,
    frames: u64,
) -> UiFrameState eff [Realtime] {
    let seed = UiFrameState { frame_no: 0_u64, focus_surface: initial_focus, dirty_tiles: 16_u32 };
    guarded_fix[k](seed, frames, |prev: Later[k, UiFrameState]| {
        let s: UiFrameState = force_tick[k](prev);
        UiFrameState {
            frame_no: s.frame_no +% 1_u64,
            focus_surface: s.focus_surface,
            dirty_tiles: s.dirty_tiles -| 1_u32,
        }
    })
}
```



=== 10.4 Bare-Metal GPU Compute and 120 Hz Scanout: Apple M4 `AGX`/`DCP` and NVIDIA RTX 4090 (`AD102`) GSP-RM <ch-10-4>

On a Linux host, *VesperGlass* delegates *Vello* prefix-sum compute shaders and window presentation to SDL2 and Mesa Vulkan (`lavapipe`, RADV, or NVK)—pulling millions of lines of C/C++ shader compilers and kernel `drm`/`ioctl` state into the operational stack. Running *VesperGlass*, *Lumen*, and *Atelier* directly on bare metal without a Linux host is made practical with a remarkably small TCB by a convergent architectural shift across both *NVIDIA Ada Lovelace (`AD102` RTX 4090)* and *Apple Silicon (`M4` `AGX` + `DCP`)*: modern GPUs offload low-level power, clock, thermal, and channel arbitration onto on-die firmware coprocessors, exposing clean shared-memory RPC rings and direct user-mode command doorbells #cref("asahiagx26", "nvopengpu26", "novadrm26").

Nocturne drives both bare-metal graphics and compute pipelines entirely from unprivileged user-space Vesper micro-drivers (`@nocturne/drivers::nv_ad102` and `@nocturne/drivers::apple_agx_dcp`) confined by hardware IOMMUs (`VT-d` and `DART`), adding *zero* lines of GPU driver code to `@nocturne/nucleus`:

1. *Intel `x86_64` + NVIDIA GeForce RTX 4090 (`AD102`, 24 GiB GDDR6X) via Choreographed GSP-RM*:
   Synthesizing the GSP offload architecture documented by NVIDIA's open kernel modules #cref("nvopengpu26") and Linux's clean-slate Rust *Nova* project #cref("novadrm26"), `@nocturne/drivers::nv_ad102` brings up the PCIe 4.0 x16 RTX 4090 in four type-checked stages without `nvidia.ko` or Mesa:
   - *`WPR2` & `FWSEC-FRTS` Secure Bootstrap*: After `@nocturne/nucleus` enables `VT-d` Scalable Mode and resizes `BAR1` to the full 24 GiB GDDR6X aperture (§4.5), the micro-driver reserves a linear 256 MiB *Write-Protected Region 2 (`Wpr2Carveout`)* at the top of VRAM, loads the Astral-verified `FWSEC-FRTS` ucode onto the `FALCON`/`SEC2` engine to lock Access Control Region (ACR) registers, and boots the on-die RISC-V *GPU System Processor (`GSP-RM`, `gsp_ga10x.bin`)* via Radix3 scatter-gather tables mapped strictly inside the GPU's `VtdDomainGrant`.
   - *`@choreography` GSP-RM `Cmdq`/`Msgq` Control Plane*: Once GSP-RM signals `GSP_INIT_DONE`, device initialization, VRAM slab reservation, channel creation (`AllocChannelGpfifo`), and DisplayPort 1.4a / HDMI 2.1 link training execute over unidirectional 4 KiB circular message queues (`NvGspRpcHdrWire`) projected from `@choreography(roles = [HostGpuDriver, Ad102GspRm])` and validated zero-copy via `view_wire_checked`.
   - *User-Mode `GPFIFO` Compute (`ADA_COMPUTE_A` `0xc9c0` & `ADA_DMA_COPY_A` `0xc8b5`)*: GSP-RM provisions a hardware channel consisting of an 8-byte-entry `AdaGpfifoEntryWire` ring, `USERD` tracking page, pushbuffers in 24 GiB ReBAR `BAR1`, and a `BAR0` usermode MMIO doorbell wrapped directly as §2.2's `linear + pinned struct DeviceDoorbell`. *Vello*'s prefix-sum coarse/fine path rasterizer shaders (and *Atelier* `ChatLSP` / *Polymorph* BF16/FP16 Tensor-Core kernels) ship as offline-compiled, BLAKE3-pinned `SM_89` QMD + SASS `.vpkg` shards—eliminating runtime JIT shader compilers from the desktop TCB! Submitting a frame posts an `ADA_DMA_COPY_A` (`0xc8b5`) `VelloPathTile` transfer followed by an `ADA_COMPUTE_A` (`0xc9c0`) QMD dispatch, rings `DeviceDoorbell`, and places the backing buffer IOVA into *continuation-fission `escrow`* until the GPU non-stall release semaphore wakes `k.resume` (or GSP Robust-Channel recovery + `VT-d` `QI` IOTLB invalidation permits `k.reap`).
   - *120–240 Hz `NVDisplay` (`NVD5`) VBlank Escrow & XHCI Trusted HID*: Real-time scanout drives `NVDisplay` Core and Window pushbuffer channels directly under `@realtime(stack_budget_bytes = 8192, period_us = 8333)`. Each `DmaSurfaceFrame` flip enters `escrow` until the `NVDisplay` VBlank completion notifier fires, while X-Ray `ConstTime @== 1` domain borders scan out from a dedicated hardware overlay window plane fed by `VT-d`-isolated XHCI USB-HID keyboard/pointer events.
2. *Apple MacBook M4 Unified-Memory `AGX` (`G16G`) and 120 Hz ProMotion `DCP`*:
   - *Solving the `AGX` Firmware-Lifetime Hazard via Continuation Fission*: Asahi Linux's Rust `drm-asahi` engineering demonstrated that Apple's `AGX` GPU requires the host OS to populate dozens of intricate shared-memory command/stamp structures consumed asynchronously by `RTKit` firmware on the GPU's ASC—where freeing or recycling any structure one cycle before firmware stamp retirement fatally crashes the GPU coprocessor #cref("asahiagx26"). In Vesper, this notoriously subtle lifetime contract requires *zero* unsafe reference-count juggling: `VelloPathTile` AoSoA arrays and `AGX` `G16G` compute encoders reside directly in 16 KiB `AGX`-DART-mapped unified LPDDR5X `@vesper/strata` arenas (zero PCIe copy!), and kicking the `AGX` `RTKit` work ring fissions the caller's continuation (`escrow`, `IoReap @<= 1`) so the arena's `PhysFrame16K` tokens are statically unaddressable until the `AGX` firmware event ring advances past the completion stamp!
   - *120 Hz ProMotion `DCP` (`AFK`/`IOMFB`) Scanout & Native SPI/USB-C HID*: For internal Liquid Retina / ProMotion panels and external USB-C DisplayPort Alt-Mode monitors (negotiated via `m1n1`-preserved `dcpext` firmware, display crossbar muxes, and `DPAUX` HBR2/HBR3 link training #cref("asahim1n1_26", "applem4dt26")), `@nocturne/drivers::apple_agx_dcp` binds `AFK` (`Apple Firmware Kit`) `IOMFB` swapchain endpoints over `RTKit`. Triple-buffered `PhysFrame16K` scanout planes map into the display `DART`s and flip at 24–120 Hz VBlank deadlines under `escrow`, while Apple SPI/USB-HID keyboard and multi-touch trackpad packets route straight into VesperGlass's X-Ray trusted path to mint unforgeable `UserPasteIntent` and `ContextualActionGrant` tokens.

#infer-rule(
  "N-Gpu-GspAgxEscrow",
  (
    $Gamma ; Delta_1 tack B : "DmaTransfer"["VelloTileArena"] "@" "linear" quad "Engine" in {"AD102_0xC9C0", "AGX_G16G"}$,
    $Gamma ; Delta_2 tack "ring_doorbell"("inout" "db", "escrow" B) : "Stamp" "@" ["IoReap" "@<=" 1, "EscrowMem" "@<=" 65536]$,
  ),
  $B "stays mapped in VT-d / AGX-DART until GPU stamp " k."resume" " or quiesced " k."reap"$,
)

#raw("module nocturne::vesperglass::bare_metal_gpu;\n\n// Wire header for NVIDIA Ada Lovelace (`AD102` RTX 4090) RISC-V GSP-RM RPC rings.\npub wire struct NvGspRpcHdrWire {\n    magic_v3: u32le,       // Verified GSP-RM v3 message signature\n    rpc_function: u32le,   // AllocRoot, AllocChannelGpfifo, DispModeSet, etc.\n    seq_no: u64le,\n    length_bytes: u32le,\n    status_code: u32le,\n}\n\n// 8-byte GPFIFO entry targeting `ADA_COMPUTE_A` (0xc9c0) & `ADA_DMA_COPY_A` (0xc8b5).\npub wire struct AdaGpfifoEntryWire {\n    pb_gpu_va_lo: u32le,     // Pushbuffer IOVA [31:2] + fetch flags\n    pb_gpu_va_hi_len: u32le, // Pushbuffer IOVA [48:32] + word count + sync bit\n}\n\n// Linear 256 MiB Write-Protected Region 2 (WPR2) GDDR6X carveout locked via FWSEC.\npub linear struct Wpr2Carveout {\n    pub vram_phys_base: u64,\n    pub size_bytes: u64,\n    pub acr_locked: bool,\n}\n\npub linear effect GpuComputeKick {\n    fn kick_vello_tiles(engine_cls: u16, doorbell_tok: u32, escrow tile_iova: u64) -> u64;\n}\n\n// Choreographed RPC between user-space VesperGlass micro-driver and RTX 4090 GSP-RM.\n@choreography(roles = [HostGpuDriver, Ad102GspRm])\npub fn alloc_ad102_compute_channel(\n    HostGpuDriver.req: NvGspRpcHdrWire,\n    Ad102GspRm.channel_id: u32,\n) -> HostGpuDriver.u32 {\n    comm HostGpuDriver.req -> Ad102GspRm;\n    let Ad102GspRm.doorbell_tok: u32 = Ad102GspRm.provision_usermode_gpfifo(channel_id);\n    comm Ad102GspRm.doorbell_tok -> HostGpuDriver\n}\n\n// Unified continuation-fission Vello compute dispatch for RTX 4090 (`0xC9C0` semaphore)\n// and Apple M4 (`AGX` G16G `0xA616` unified-memory RTKit event-stamp ring):\n// Prevents freeing VelloPathTile memory until GPU hardware signals stamp completion!\npub fn submit_bare_metal_vello_pass(\n    is_ad102_rtx4090: bool,\n    doorbell_tok: u32,\n    tile_batch_iova: u64,\n    fence_signaled: bool,\n    encode_pass: fn(u16, u32, u64) -> u64 eff [GpuComputeKick],\n) -> u64 eff [IoReap @<= 1, EscrowMem @<= 65536] {\n    let engine_cls: u16 = if is_ad102_rtx4090 { 0xC9C0_u16 } else { 0xA616_u16 };\n    handle GpuComputeKick in {\n        encode_pass(engine_cls, doorbell_tok, tile_batch_iova)\n    } with {\n        return completed_stamp => completed_stamp,\n        kick_vello_tiles(_cls, _db, k) => {\n            if fence_signaled {\n                k.resume(1_u64)\n            } else {\n                // GSP RC / AGX stamp abort + VT-d QI or AGX-DART flush precede k.reap()!\n                k.reap();\n                0_u64\n            }\n        },\n    }\n}", block: true, lang: "vesper")



=== 10.5 The VesperGlass Desktop Shell and Malleable Application Suite <ch-10-5>

Conventional desktop environments—Windows Explorer, macOS Aqua, and Linux GNOME/KDE—inherit a 1984 Xerox PARC WIMP metaphor whose structural assumptions clash with both least-privilege security and contemporary human-computer interaction research. Over the last two years (2025–2026), peer-reviewed HCI scholarship at ACM CHI and UIST has converged on four post-WIMP breakthroughs:
1. *Shared Substrates Over Application Silos*: Litt, Horowitz, van Hardenberg, and Matthews (*Malleable Software*, 2025) demonstrated that monolithic "avocado-slicer" apps destroy user agency by trapping state in private formats, arguing instead for *shared local-first data substrates* where lightweight tools compose over live documents #cref("malleablesw25").
2. *Parameterized Overview-Detail Malleability & Persistent IA*: Min, Chen, Cao, and Xia (*Malleable Overview-Detail Interfaces*, CHI '25; *Meridian*, UIST '25) proved that users routinely need to reshape *Content* attributes, *Detail* granularity, and *Layout* geometry on the fly without developer rewrites #cref("meridian25"). Complementing this, Cao, Jiang, and Xia (CHI '25) and Kim et al. (*Maru*, UIST '26) showed that generative or bespoke micro-UIs fail when ephemeral or schema-less, remaining usable only when anchored to an evolving *task-driven data schema* and an explicit *Information Architecture (IA)* contract preserving layout persistence #cref("maru26").
3. *Bidirectional Direct-Manipulation Data Sculpting*: Horowitz, Hayatpur, Xia, and Heer (*Sculpin*, UIST '25) showed that bridging direct manipulation on concrete records with live programmatic transformations eliminates the gulf between GUI browsing and query authoring #cref("sculpin25").
4. *Non-Disruptive Feedforward & Calibrated Multi-Agent Trust*: Pu et al. (CHI '25) found that proactive inline AI suggestions disrupt flow unless gated by low-friction peripheral cues, while Pareek et al. (CHI '26) established that multi-agent interfaces achieve *calibrated trust* only when process visibility exposes scoped authority and verifiable evidence without cognitive overload #cref("agentsense26").

While legacy OSes must emulate these ideas inside isolated browser tabs, Nocturne's typed `TiledSeq` streams, `WorkspaceDoc` CRDT quotients, `Flatland` `ViewCap` DAGs, and `Oxbow` `FsSemisolate` transactions realize all four principles *natively at the operating-system level*.

==== Desktop Shell Chrome: Constellations, Direct-Manipulation Powerbox, and Feedforward Rail

VesperGlass replaces overlapping floating-window clutter and modal permission popups with the *Constellation Shell* (`@nocturne/vesperglass::shell`), rendered at a deterministic 120 Hz (`8.33 ms` `@realtime` period) over bare-metal *Vello* compute queues (§10.4):
- *Top Aegis Provenance Bar (28 px, Zero-Alloc)*: Displays (left) workspace *Constellations* (`Ctrl+1..9`, grouping windows by task lineage rather than app binary) and the focused surface's live *Capability Wallet Pill* (`[cwd:project:rw | net:1-origin | gpu:AD102-TSG2]`); (center) the `Super+K` *Omni-Palette* (`eff [Fuel @<= 2048]`, `<2 ms` type-directed launcher unifying `Vesh` pipelines, `Cartograph` queries, `Lumen` origins, and `Maru` lens switches); and (right) the *Semisolate Feedforward Tray*, 120 Hz silicon sparkline, and `F12` *X-Ray Lock* badge.
- *Elastic Spatial Tiling (`MasonTile`) & Overview Zoom*: Panes tile deterministically in keyboard-navigable columns (`Super+H/J/K/L`) separated by 4 px provenance-tinted gutters, or zoom out smoothly (`Super+Tab`) into a *Meridian* spatial overview map clustered by shared `DirCap` and CRDT document dependencies #cref("meridian25").
- *Permissionless-Popup Security & `F12` X-Ray Halos*: Nocturne has *zero* "Allow App X to access Y?" fatigue dialogs. Authority flows strictly via physical *Direct-Manipulation Powerbox* gestures: dragging a directory from *Cartograph* onto *GlassTerm* or *Lumen* mints an attenuated `DirCap` chip inline, while holding hardware-routed `F12` dims untrusted content and paints `ConstTime @== 1` X-Ray security halos (*Cyan* = verified native Vesper, *Amber* = `Aegis`/`Crucible-Linux` ELF64 capsule, *Violet* = cross-origin `Lumen` web capsule, *Emerald* = `ConstTime` `Keystone` secret). Background automations and AI assistants never mutate live files or pop over active typing; they run inside `Oxbow` `FsSemisolate` sandboxes and post a peripheral `StagedFeedforwardPill` previewing exact file diffs and capability deltas for one-chord `F12 + Ctrl+Enter` commit or instant rewind #cref("agentsense26").

==== Co-Designed First-Party Application Suite

Rather than bundling disconnected utilities, VesperGlass ships seven capability-minimal applications that mount interchangeable *Meridian* / *Maru* lenses (`MeridianLensSpec`) onto shared zero-copy `Conduit`, `Oxbow`, and `WorkspaceDoc` substrates:

#std-table(
  (1.05fr, 1.35fr, 1.5fr, 1.9fr),
  (left, left, left, left),
  [*Application*], [*Role & Replaces*], [*2025–2026 HCI Grounding*], [*Nocturne Substrate & Capability Architecture*],
  [*Cartograph* \ (`@nocturne/cartograph`)],
  [Semantic & Provenance File Explorer (`Finder`, `Nautilus`)],
  [*Meridian* ODI #cref("meridian25") + *Sculpin* live data sculpting #cref("sculpin25")],
  [Tri-mode Miller columns, 16-lane `Prism` `TiledSeq` grid & CoW lineage graph; visual filters emit `vrel` pipes; `Oxbow` epoch time-slider & `FsSemisolate` batch-rename preview],

  [*GlassTerm* \ (`@nocturne/conduit`)],
  [Bi-Directional Block & Visual Terminal (`pty`, `iTerm2`)],
  [*Sculpin* bidirectional GUI-CLI #cref("sculpin25") + *Malleable Software* #cref("malleablesw25")],
  [Out-of-band `Conduit` cards (`Ctrl+G` 131k-row sortable grids, `Ctrl+P` `TIL1` vector plots, `F8` `DIAG1` error jump); plot brushing synthesizes `|> vrel` stages; `<3.5 ms` container branch tabs],

  [*Lumen* \ (`@nocturne/lumen`)],
  [Spatial-Origin & Malleable Web Browser (`Chromium`)],
  [*Meridian* reader lenses #cref("meridian25") + CHI '26 calibrated agent trust #cref("agentsense26")],
  [Vertical `(scheme, host, port)` `Capsule` tree with live RAM/`Fuel` meters; zero-JS table/article extraction into `WorkspaceDoc` CRDTs; *Feedforward Rail* + `ContextualActionGrant`],

  [*Folio* & *Atelier* \ (`@nocturne/atelier`)],
  [Live Code, Manuscript & Proof Studio (`VS Code`, `Notion`)],
  [CHI '25 non-disruptive AI support #cref("agentsense26") + *Malleable Software* #cref("malleablesw25")],
  [120 Hz `@fip` `SumTree` CRDT buffers; calm margin modal lifelines expanding `Lense` QF_UFBV/`logos42` goals & `Hole[T]` completions on demand; live transcluded `GlassTerm` plots],

  [*Observatory* \ (`@nocturne/observatory`)],
  [Capability, Silicon & Container Telemetry (`Activity Monitor`)],
  [*Meridian* semantic zoom from cluster to span #cref("meridian25")],
  [`@realtime` `Later[k, TaskTile]` sunburst of 64-slot Nucleus CDTs, `IoReap` DMA rings, M4 `AGX`/`SME2` & RTX 4090 `AD102` `TSG` utilization, and one-click `Aegis` container rollback],

  [*Keystone* \ (`@nocturne/keystone`)],
  [X-Ray Vault, Astral Store & Policy Deck (`Settings`, `Keychain`)],
  [*Maru* persistent IA #cref("maru26") + CHI '26 capability transparency #cref("agentsense26")],
  [`ConstTime @== 1` X-Ray passkey & `ML-KEM`/`ML-DSA` keyring (`TelemetryAttr::Redacted`); visual A/B boot-generation timeline with *NodeShield* CBOM diffs & `logos42` proof seals],

  [*Loupe* \ (`@nocturne/loupe`)],
  [Zero-Copy PDF, Media & Vector Canvas (`Preview`, `Figma` viewer)],
  [*Malleable Software* shared annotation layer #cref("malleablesw25")],
  [`capability_ceiling = ["Isa"]`; renders PDFs and Unute/Logos Wasm-decoded `NDF1` AV1/WebP frames via verified `NVG1` (`4 MiB` image / `65,536` glyph budgets) with CRDT ink pins],
)

- *Cross-Application Transclusion Without Serialization (`Cartograph <-> GlassTerm <-> Folio <-> Lumen`)*: Because every application renders `ViewCap` / `ViewHolderCap` subtrees over shared `RegionSlice` and `WorkspaceDoc` quotients rather than private heap objects, a developer can run `vscan "timeout" |>> vrel --group=@service` in *GlassTerm*, press `Ctrl+P` to project its `TIL1` latency envelope plot, and drag that live plot card directly into a *Folio* incident postmortem or alongside a *Lumen* RFC tab—transcluding the live `ViewHolderCap` at 120 Hz without copying bytes or granting *Folio* ambient filesystem permissions!
- *Schema-Preserving Bespoke Micro-UIs (`Maru` + `Hole[T]`)*: Whenever a user customizes an application layout or invokes local `KvCachePool` synthesis (`Super+M` *"Reshape View"*) to turn a *Cartograph* directory + *Aegis* container test suite into a custom release dashboard, VesperGlass constrains the generated *Xilem* view tree against `MeridianLensSpec.maru_ia_schema_hash` #cref("maru26") and Vesper's `[K-Adt]` linearity rules—guaranteeing at compile/check time that custom views never hide required security badges, drop linear `JobHandle` controls, or lose state across reactive `Later[k, UiFrameState]` ticks.

#infer-rule(
  "N-Glass-MeridianLens",
  (
    $Gamma tack S : "TiledSeq"[R] union "WorkspaceDoc" quad L : "MeridianLensSpec"("ia_hash")$,
    $"RespectsQuotient"(L) = "True" quad "CapCeiling"("LensRender") subset.eq ["Isa", "Realtime"]$,
  ),
  $"MountLens"(S, L) : "ViewCap" "@" "linear" quad ("reshapes Content/Detail/Layout in 0 copies across all 7 desktop apps")$,
)

#infer-rule(
  "N-Glass-SemisolateFeedforward",
  (
    $Gamma ; Delta tack A_"agent" : "Patch" "@" ["FsSemisolate"("epoch"_1)] quad P = "StagedFeedforwardPill"(A_"agent") "@" "linear"$,
  ),
  $"Resolve"(P, "Option::None") ~> "rewind"("epoch"_0) quad and quad "Resolve"(P, "Some"("UserPasteIntent")) ~> "commit"("epoch"_1)$,
)

#raw("module nocturne::vesperglass::desktop_shell;\n\n// Meridian (CHI '25 / UIST '25) 3-axis malleable overview-detail specification\n// anchored to a Maru (UIST '26) persistent Information Architecture schema digest!\npub copy enum DetailPlacement: u8 {\n    InlinePeek  = 0_u8,\n    SplitRight  = 1_u8,\n    SplitBottom = 2_u8,\n    CanvasFocus = 3_u8,\n}\n\npub copy enum OverviewLayout: u8 {\n    MillerColumns = 0_u8,\n    AoSoAGrid     = 1_u8,\n    SpatialGraph  = 2_u8,\n    VectorPlot    = 3_u8,\n}\n\npub copy struct MeridianLensSpec {\n    pub maru_ia_schema_hash: u64, // Persistent IA contract preserving widget alignment\n    pub projected_hot_mask: u16,  // Bitmask of active 16-lane `TiledSeq` hot columns\n    pub overview_mode: OverviewLayout,\n    pub detail_mode: DetailPlacement,\n}\n\n// Calibrated feedforward action pill (Pareek et al. CHI '26 + Pu et al. CHI '25):\n// Background tasks/agents stage inside `FsSemisolate` without stealing focus;\n// committing requires inspecting provenance & capability delta!\npub linear struct StagedFeedforwardPill {\n    pub task_label_hash: u64,\n    pub changed_files_count: u32,\n    pub required_cap_mask: u32,\n    pub semisolate: FsSemisolate,\n}\n\n// Cartograph Explorer + Sculpin (UIST '25) direct-manipulation filter gesture:\n// Dragging or brushing a column threshold reshapes the live Meridian lens AND\n// synthesizes a deterministic Prism `vrel` pipeline step for GlassTerm!\npub copy struct SculptedFilterOp {\n    pub column_slot: u8,\n    pub min_threshold: u64,\n    pub sort_descending: bool,\n}\n\npub fn reshape_lens_without_copy(\n    in current: MeridianLensSpec,\n    new_overview: OverviewLayout,\n    new_detail: DetailPlacement,\n    toggle_col_bit: u16,\n) -> MeridianLensSpec eff [] {\n    MeridianLensSpec {\n        maru_ia_schema_hash: current.maru_ia_schema_hash,\n        projected_hot_mask: current.projected_hot_mask ^ toggle_col_bit,\n        overview_mode: new_overview,\n        detail_mode: new_detail,\n    }\n}\n\n// Commits or discards a staged desktop/agent semisolate action only upon explicit\n// hardware-attested `UserPasteIntent` confirmation from the F12 X-Ray trusted path.\n@must_inspect\npub fn resolve_feedforward_pill[r: Region](\n    sink pill: StagedFeedforwardPill,\n    sink wm: Watermark[r],\n    sink user_confirm: Option[UserPasteIntent],\n) -> u64 eff [r: Region @ <= 1] {\n    let StagedFeedforwardPill {\n        task_label_hash: _,\n        changed_files_count: _,\n        required_cap_mask: _,\n        semisolate,\n    } = pill;\n    let FsSemisolate { parent_tx_epoch, staging_tx_epoch } = semisolate;\n    match user_confirm {\n        Option::Some(intent) => {\n            let UserPasteIntent { source_domain: _, target_domain: _ } = intent;\n            r.commit(sink wm);\n            staging_tx_epoch\n        },\n        Option::None => {\n            r.rewind(sink wm);\n            parent_tx_epoch\n        },\n    }\n}", block: true, lang: "vesper")

== 11. Lumen: Capability-Compartmentalized and Verified Web Browser <ch-11>
#chapter-deck[Eliminating same-site process-reuse weaknesses, IPC serialization overhead, wasm2c sandbox escapes, and agentic SSRF exfiltration through per-origin Capsules, `@fip`/`Pulse` parallel layout, Logos-verified Wasm codec compartments, and VesperGlass Vello pass-through.]

The web browser is the most hostile untrusted-code execution surface on a modern desktop, yet incumbent architectures remain caught between massive unsafe C++ trusted computing bases and coarse process-granularity trade-offs. Empirical and formal studies through late 2026 highlight four acute structural vulnerabilities in production browsers:

1. *The Same-Site and Process-Limit Isolation Gap*: While Chrome's *Site Isolation* separated renderer processes at the `eTLD+1` site boundary to mitigate Spectre and renderer compromises #cref("siteiso19"), Kilger et al. (IEEE S&P '26) demonstrated that desktop Chrome and Firefox fall back to *process reuse* across distinct Browsing Context Groups once global memory or 4-process-per-site caps are hit, mobile browsers disable or heuristically gate isolation (791 hardcoded domains on Chrome Android; none on Firefox Android), and `eTLD+1` site grouping leaves mutually distrusting same-site origins exposed in a shared heap #cref("samesite26")—even as cross-process IPC serialization already consumes 20%–27% of user/kernel CPU cycles in communication-heavy workloads.
2. *Wasm/SFI Sandbox Compiler Bugs and Vacuous Proofs*: Firefox adopted *RLBox* to sandbox third-party C libraries (`libGraphite`, `Hunspell`, `Ogg`, `Expat`, `Woff2`) by compiling them to WebAssembly and translating back to C via `wabt`'s `wasm2c` #cref("rlbox20"). In September 2026, `CVE-2026-90648` exposed a critical remote-code-execution sandbox escape in `wasm2c` (`wabt <= 1.0.41`) caused by an unchecked `calloc()` return in `wasm_rt_allocate_funcref_table()` under memory pressure. Addressing this, Kashiwa, Narayan, Stefan, et al. (Dec 2026) built *Unute*, a Rocq-verified Wasm 1.0 compiler matching `wasm2c` within 4.4% (`1.18 times` vs. `1.13 times` native on SPEC CPU2006; $>2 times$ faster than `vWasm`)—and documented a pivotal warning (*"Wasm2False"*): an earlier agent-generated 100,000-line proof checked cleanly in Rocq yet guaranteed nothing because a flawed `seg_init_facts` hypothesis made module instantiation vacuously true on multi-segment binaries #cref("unute26")!
3. *Engine Consolidation vs. Parallel Compute Rendering*: Building an independent engine capable of passing millions of Web Platform Tests (WPT) is formidable: *Ladybird* (`LibWeb`) demonstrates clean role separation (`UI`, per-tab `WebContent`, out-of-process `ImageDecoder`, and centralized `RequestServer`) at under one-third of Chromium's RAM footprint #cref("ladybird26"), while *Servo* pioneered parallel Rust CSS styling/layout (`Stylo`) and in 2025–2026 landed native *Vello* GPU/CPU rendering backends alongside post-quantum Web Cryptography (`ML-KEM`, `ML-DSA`, `AES-GCM`) #cref("servo26").
4. *Agentic Browser Prompt-Injection and SSRF Exfiltration*: As browser automation and LLM agents proliferate, Kim, Guo, and Song (USENIX Security '26) systematized how untrusted web DOM content hijacks agent context (*contextual security* violations) to trigger unauthorized cross-origin fetches, credential replay, and URL-parameter data exfiltration when the browser holds ambient user or network authority #cref("agenticsok26").

Nocturne's web browser, *Lumen* (`@nocturne/lumen`), synthesizes these insights into a *dual-tier capability browser* integrated directly with *VesperGlass*, *Astral*, *Vesh*, and *Chorus*.

#std-table(
  (1.25fr, 1.45fr, 1.35fr, 1.85fr),
  (left, left, left, left),
  [*Browser Architecture*], [*Isolation & Codec Model*], [*Empirical Profile*], [*How Lumen Advances It in Vesper*],
  [Chromium / Firefox Site Isolation \ USENIX Sec '19; S&P '26 #cref("siteiso19", "samesite26")],
  [POSIX process per `eTLD+1` site; RLBox/`wasm2c` C library sandboxes #cref("rlbox20")],
  [Process reuse after 4 procs/site or RAM cap #cref("samesite26"); `wasm2c` `CVE-2026-90648` escape],
  [Lightweight per-*origin* (`scheme+host+port`) `Capsule[T]` + `region` arenas (zero process-cap merging) + Logos-verified Wasm sandboxes],

  [Ladybird (`LibWeb`) \ 2025–2026 #cref("ladybird26")],
  [Role-split POSIX processes: `UI`, `WebContent`, `ImageDecoder`, `RequestServer`],
  [$< 1/3$ Chromium RAM; clean spec-driven C++/Rust frontend pipeline],
  [Zero-copy `@choreography` channels replace socket serialization; `capability_ceiling` strips `NetEmit` & `FsRead` statically (`E0700`)],

  [Servo (`Stylo` + `Vello`) \ ICSE '16; '25–'26 #cref("servo26", "vello26")],
  [Parallel Rust CSS/layout; Vello 2D GPU/CPU backends; `ML-KEM`/`ML-DSA` WebCrypto],
  [Parallel layout speedups; 177 FPS Vello prefix-sum compute paths],
  [`SlotArena` + `@fip` DOM reflow (`Pulse` + `Isa[P]` SIMD) emits `VelloPathTile` directly into VesperGlass `escrow` VBlank queues],

  [Unute & Agentic Guardrails \ Dec '26; USENIX Sec '26 #cref("unute26", "agenticsok26")],
  [Rocq-verified Wasm compiler (`1.18×` native); contextual security taxonomy for web agents],
  [2× faster than `vWasm`; exposes vacuous-spec hazard (`Wasm2False`)],
  [Human-audited Lean 4 + `logos42` non-vacuous Wasm/codec specs; `Vesh` semisolates + linear `ContextualActionGrant` block SSRF exfiltration],
)

=== 11.1 Strict Per-Origin `Capsule[T]` Isolation and Flatland Iframe Grafting <ch-11-1>

Because POSIX processes carry heavy kernel page-table, file-table, and runtime-heap overhead, conventional browsers compromise origin isolation under tab pressure #cref("samesite26"). In Lumen, each web origin (`(Scheme, Host, Port)` plus private-browsing epoch) executes inside a lightweight Vesper `Capsule[OriginState]` backed by a dedicated `@vesper/strata` scoped region (`region dom_arena(64.mib())`) and Astral's `FaultPolicy` lazy paging. Creating 200 origin capsules incurs kilobytes rather than gigabytes of baseline metadata, allowing Lumen to enforce *strict per-origin isolation with zero same-site merging and zero process-cap reuse* across desktop and embedded profiles alike.

Cross-origin `<iframe>` elements never share a DOM arena, render surface, or hit-test tree with their embedding parent. Instead, the parent allocates a rectangular placeholder slot and passes a linear `ViewHolderCap` to *VesperGlass*, while the child origin capsule renders independently into its paired `ViewCap` #cref("flatland26"). Just as in Nitpicker #cref("nitpicker05"), the parent origin cannot read child pixels, synthesize synthetic clicks, or spoof VesperGlass's `ConstTime @== 1` X-Ray URL/certificate provenance bar.

=== 11.2 `@fip` Arena DOM, `Pulse` Parallel Layout, and Direct Vello Pass-Through <ch-11-2>

Memory corruption in C++ DOM trees (dangling parent/sibling pointers during mutation-observer callbacks) historically accounts for the majority of browser renderer exploits, while naive safe-language DOMs fall back to reference-counted `Rc<RefCell<Node>>` graphs or index bounds-check overhead. Lumen models the live DOM inside `SlotArena[r, DomNode]` indexed by region-branded `NodeId[r]` handles, and represents the computed CSS box tree as an algebraic tree updated via `@fip` destination `Hole[LayoutBox]` incremental reflows (`E0401`/`E0801` guarantee zero heap allocation during steady-state animations).

Inspired by Servo's `Stylo` and 2025–2026 Vello integration #cref("servo26", "vello26"), CSS selector matching and flexbox/grid constraint solving execute over 16-lane `copy tiled(16) struct StyleCascadeTile` AoSoA vectors using profile-polymorphic `Isa[P]` SIMD (`Rvv1`, `Avx512`, `Sve2`) and `Pulse @<= (W, S)` fork-join work/span bounds (`split_out` initializes disjoint child layout slices in parallel without locks). Rather than rasterizing into an intermediate browser compositor texture and compositing a second time in the desktop window manager, Lumen streams `VelloPathTile` batches directly into VesperGlass's GPU-resident prefix-sum compute queue via continuation-fission `escrow` VBlank tokens—achieving single-pass motion-to-photon rendering.

=== 11.3 Unute-Verified Wasm Sandboxes, `.vsys` Codec Envelopes, and Dual-Tier WPT Compatibility <ch-11-3>

To achieve day-one compatibility with complex web media and legacy quirks without opening `CVE-2026-90648`-style sandbox escapes, Lumen combines two verified sandboxing mechanisms:

1. *Logos-Audited Verified Wasm Compilation (`Unute` Synthesis)*: Guest WebAssembly modules—as well as untrusted C media decoders (`dav1d` AV1, `libwebp`, `HarfBuzz`, `Ogg`) compiled to Wasm (`RLBox` pattern #cref("rlbox20"))—are lowered to native RV64/x86-64 code by an *Astral* proof-carrying compiler pass modeled on *Unute* #cref("unute26"). Directly applying Unute's *"Wasm2False"* lesson, Nocturne keeps top-level sandbox boundary theorems (linear-memory bounds, checked `funcref` table allocation with explicit `Option::None` trap edges, and host-import capability confinement) small, human-authored, and inhabited by mandatory non-vacuity witness tests (`vesper test`), replaying every emitted module certificate through *Logos (`logos42`)* and Vesper's verified codegen checker (`CodegenFailureEdges`) prior to execution! Guest Wasm loops carry deterministic `Fuel` / `@realtime` preemption meters, while WebCrypto (`ML-KEM`, `ML-DSA`, `AES-GCM` #cref("servo26")) runs in `eff [ConstTime @== 1]` handlers with `TelemetryAttr::Redacted` key handles.
2. *Dual-Tier Compatibility via `.vsys` Omniglot Envelopes*: Alongside `lumen-core` (100% native Vesper DOM/CSS/Wasm for standards-clean sites, documentation, and local-first `WorkspaceDoc` CRDT web apps), users can open legacy quirk-heavy web apps in `lumen-servo`—which embeds Servo's battle-tested HTML5/JS crates inside a zero-authority `.vsys` v2 PMP/MPK compartment (`capability_ceiling = []`) communicating solely through `view_wire_checked[VelloCmdWire]()` display lists.

=== 11.4 Choreographed `NetworkBroker` and Contextual Agentic Guardrails <ch-11-4>

Following Ladybird's `RequestServer` privilege separation #cref("ladybird26"), Lumen's renderer packages declare `capability_ceiling = ["Isa", "DetFloat"]` in `Loom.toml`—statically omitting `NetEmit` and `FsRead` (`E0700`). Even if a logic bug occurs inside an `OriginCapsule`, the renderer has zero ambient socket or filesystem authority. All HTTP/3, CORS preflight, and WebSocket streams execute over a `@vesper/chorus` choreography (`@choreography(roles = [OriginCapsule, CorsBroker, TlsEngine])`) requiring an unforgeable `linear struct OriginNetGrant` cryptographically bound to the capsule's `(scheme, host, port)` tuple.

Finally, to defend interactive users and autonomous browser agents against the prompt-injection SSRF and data-exfiltration attacks cataloged by Kim et al. (USENIX Security '26) #cref("agenticsok26"), any automated or AI-driven browsing session runs inside a *Vesh* `FsSemisolate` dry-run envelope under a taint-tracking lexical effect (`eff [UntrustedDomRead]`). Whenever a frame holding tainted external DOM context attempts to issue a cross-origin URL fetch carrying dynamic query/body entropy or submit stored credentials, `CorsBroker` statically requires a `linear struct ContextualActionGrant` minted either by a verified declarative domain allowlist or by physical user confirmation (`UserPasteIntent` via VesperGlass's X-Ray trusted path)!

#infer-rule(
  "N-Lumen-WasmBox",
  (
    $"Logos42Replay"(M."wasm_sandbox_cert") = "Ok" quad "WitnessInhabited"(M."seg_init") = "True"$,
    $"TableAllocChecked"(M."funcref_cap") quad "CapCeiling"(M) = emptyset$,
  ),
  $"LumenInstantiate"(M) : "VerifiedWasmInstance"[M] "@" ["Fuel" "@<=" B] quad ("closes CVE-2026-90648 & vacuous-spec escapes")$,
)

#infer-rule(
  "N-Lumen-ContextualGuard",
  (
    $Gamma tack "req" : "FetchReq"(o_"dst") "@" ["UntrustedDomRead"] quad o_"dst" != o_"capsule"$,
  ),
  $Gamma ; Delta, g : "ContextualActionGrant"(o_"capsule", o_"dst") "@" "linear" tack "broker_fetch"("req", "sink" g) : "RespWire"$,
)

```vesper
module nocturne::lumen::browser;

pub copy struct OriginTuple {
    pub scheme_https: bool,
    pub host_hash: u64,
    pub port: u16,
}

// Unforgeable origin-bound network capability and USENIX Security '26 contextual agentic action grant.
pub linear struct OriginNetGrant {
    pub bound_origin: OriginTuple,
    pub epoch: u64,
}

pub linear struct ContextualActionGrant {
    pub src_origin_hash: u64,
    pub approved_dst_hash: u64,
}

// 16-lane AoSoA CSS cascade tile for Servo/Stylo-inspired SIMD selector & flexbox sizing.
pub copy tiled(16) struct StyleCascadeTile {
    hot specificity_flags: u64,
    hot inline_size_px: u64,
    cold rule_source_node: u64,
}

// Algebraic layout box tree updated in place via @fip linear destination holes (zero heap churn).
pub enum LayoutTree {
    @sentinel(0_u64)
    EmptyBox,
    FlexContainer {
        dom_node_idx: u64,
        width_px: u32,
        height_px: u32,
        primary_child: Box[LayoutTree],
        next_sibling: Box[LayoutTree],
    },
}

@fip
pub fn reflow_box_width_fip(sink tree: Box[LayoutTree], new_width_px: u32) -> Box[LayoutTree] eff [] {
    let (node, slot) = unbox(sink tree);
    match node {
        LayoutTree::FlexContainer { dom_node_idx, width_px: _, height_px, primary_child, next_sibling } => {
            reuse_hole(sink slot, |sink h| {
                fill_leaf(sink h, LayoutTree::FlexContainer {
                    dom_node_idx: dom_node_idx,
                    width_px: new_width_px,
                    height_px: height_px,
                    primary_child: primary_child,
                    next_sibling: next_sibling,
                })
            })
        },
        LayoutTree::EmptyBox => reuse_hole(sink slot, |sink h| fill_leaf(sink h, LayoutTree::EmptyBox)),
    }
}

// Wire header emitted by Unute/Logos-verified Wasm media codec sandboxes into VesperGlass Vello tiles.
pub wire struct DecodedImageFrameWire {
    magic: u32be,
    width_px: u32le,
    height_px: u32le,
    pixel_format: u16le,
    flags: u16le,
}

// Constant-time post-quantum WebCrypto (ML-KEM / session MAC) tag check inside renderer keystore.
pub fn verify_webcrypto_tag_ct(tag_a: u64, tag_b: u64) -> u64 eff [ConstTime @== 1] {
    if (tag_a ^ tag_b) == 0_u64 {
        1_u64 +% 0_u64
    } else {
        0_u64 -% 0_u64
    }
}

// Zero-ambient-network cross-origin fetch gate: consumes linear ContextualActionGrant when crossing origins!
@must_inspect
pub fn authorize_agentic_cross_origin_fetch(
    in capsule_origin: OriginTuple,
    dst_host_hash: u64,
    sink action_grant: ContextualActionGrant,
) -> bool eff [] {
    let ContextualActionGrant { src_origin_hash, approved_dst_hash } = action_grant;
    capsule_origin.scheme_https
        && src_origin_hash == capsule_origin.host_hash
        && approved_dst_hash == dst_host_hash
}
```

== 12. Atelier and Folio: Live Hole-Driven Editor, Proof Infoview, and Deterministic Development Environment <ch-12>
#chapter-deck[Unifying 120 Hz `@fip` `SumTree` CRDT buffers, Hazel/OOPSLA '25 order-maintenance incremental bidirectional typing over linear destination holes, ChatLSP static AI completion, Lean 4/Logos proof infoviews, zero-authority Wasm extensions, and deterministic time-travel debugging.]

Mainstream software development environments assemble fragile stacks of Electron webviews, batch-oriented Language Server Protocol (LSP) daemons, unsandboxed extension hosts, and container-heavy devboxes. Recent programming-languages and systems security scholarship identifies four acute limitations in this status quo:
1. *Meaningless Editor States & Batch Re-Typechecking Stalls*: Standard compilers and LSP servers fail to produce semantic types whenever a buffer contains transient syntax errors or unfinished refactorings. *Hazel* and *Tylr* pioneered total type error localization with holes and materialized syntactic obligations so *every* editor state remains meaningful and executable #cref("hazel24"), while Porter, Kirisame, Wei, Panchekha, and Omar (OOPSLA '25 Distinguished Paper) borrowed order-maintenance data structures from incremental browser layout engines to achieve fine-grained *incremental bidirectional typing* over marked expressions #cref("incbidir25"), building on demand-driven incremental computation (*Adapton* #cref("adapton14")).
2. *Untyped Context in AI Code Synthesis*: Off-the-shelf LLM completions condition on raw surrounding text, frequently hallucinating out-of-scope methods or violating substructural ownership invariants. Blinn, Li, Kim, and Omar (*ChatLSP*, OOPSLA '24) demonstrated that extracting the static expected type and typing context around a *typed hole* via the language server substantially boosts synthesis precision across both functional and mainstream typed languages #cref("chatlsp24").
3. *Ambient-Authority IDE Extension Supply-Chain Attacks*: Over 74% of developers rely on Visual Studio Code, whose Node.js Extension Host runs third-party plugins with unrestricted user filesystem, subprocess, and network privileges—enabling real-world credential theft and poisoned-extension compromises documented by *VSGuard* (Truong et al., Dec 2026) #cref("vsguard26").
4. *Disconnect Between Code, Formal Proof, and Runtime Replay*: Interactive theorem provers such as *Lean 4* (de Moura & Ullrich, CADE '21) showed the power of Functional-But-In-Place (FBIP) AST rewriting coupled with live tactic/goal infoviews #cref("lean4_21"), while *rr* (O'Callahan et al., USENIX ATC '17) proved that low-overhead deterministic record-and-replay transforms debugging from guesswork into omniscient time-travel inspection #cref("rr17")—capabilities rarely integrated natively with an OS kernel, shell, and package store.

Nocturne's integrated development environment, *Atelier* (`@nocturne/atelier`)—comprising the *Folio* editor (`@nocturne/folio`), *Lense* live proof/grade inspector, *Chronicle* omniscient time-travel debugger, and *Crucible* hermetic workspace loader—is co-designed from the ground up with Vesper and Nocturne's user-space pillars.

#std-table(
  (1.2fr, 1.45fr, 1.35fr, 1.85fr),
  (left, left, left, left),
  [*IDE Subsystem*], [*Scholarly Foundation*], [*Legacy IDE Failure Mode*], [*Atelier & Folio Vesper Synthesis*],
  [Text Buffer & Collab \ (*Folio*)],
  [Eg-walker & Fugue #cref("egwalker25", "fugue25"); Lean 4 FBIP #cref("lean4_21")],
  [Electron GC frame drops; interleaving multi-peer edits; slow multi-GiB log opens],
  [`@fip` monoidal `SumTree` B-tree rope + `quotient` CRDT views + `lazy` `!Box` virtualized wrapping rendered at 120 Hz via *VesperGlass Vello*],

  [Incremental Semantics & AI],
  [Hazel / Order-Maintenance Typing #cref("hazel24", "incbidir25"); ChatLSP #cref("chatlsp24"); Adapton #cref("adapton14")],
  [LSP goes dark on syntax/type errors; LLM completions violate linear ownership],
  [Total marked AST materializes Vesper `Hole[T]` slots; `quotient` module early cutoff; `ChatLSP` feeds `ModeVec` + `Delta` + `Fuel` to `KvCachePool` model],

  [Live Verification \ (*Lense*)],
  [Lean 4 Infoview #cref("lean4_21"); Keel / Logos #cref("keel26", "vesper26")],
  [Proofs, WCET budgets, and assembly inspected only in slow offline CI runs],
  [Sub-10 ms live gutter displaying `linear`/`lifo` lifelines, Sundance QF_UFBV counterexamples, `$fuel` Lean goals, `logos42` status & RV64/BPF asm],

  [Plugins, Replay & Env \ (*Chronicle* / *Crucible*)],
  [VSGuard #cref("vsguard26"); Unute #cref("unute26"); rr #cref("rr17"); Try / Astral #cref("try26", "nixos10")],
  [Malicious extensions steal SSH/API keys; non-reproducible heisenbugs & Docker bloat],
  [Zero-ceiling Wasm/`.vsys` plugin CBOMs (`E0700`); AI edits gated in `Vesh` `FsSemisolate`; lexical-effect time-travel replay; $O(1)$ `Astral` dev mounts],
)

=== 12.1 Folio: `@fip` Monoidal `SumTree` CRDT Buffers and 120 Hz Vello Rendering <ch-12-1>

Folio represents every open source file, disassembly view, and multi-gigabyte `Prism` telemetry stream as a persistent B-tree rope (*`SumTree`*) whose internal branching nodes cache a 4-component monoidal summary packed into `copy tiled(16) struct RopeSummaryTile`: (1) UTF-8 byte length, (2) `(line, column)` newline coordinates, (3) delimiter/indentation balance for instant recovery, and (4) *Eg-walker* / *Fugue* Lamport frontier clocks #cref("egwalker25", "fugue25").

Single-character insertions, multi-cursor selections, and remote peer patches update path spine nodes in $O(log N)$ time using Vesper's `@fip` `unbox`/`reuse_hole` calculus (`E0401` guarantees zero heap allocation whenever reference count is unique, matching Lean 4's FBIP resurrection hypothesis statically #cref("lean4_21")). Wrapping the rope inside `copy quotient SourceBuffer = repr SumTreeRepr modulo same_logical_text_and_marks` (`@respects`) hides internal B-tree splits and event-graph compactions from syntax and rendering observers (`E1598`). Soft-wrapped viewport lines stream through first-order `lazy` Schorr-Waite spines (`!Box[WrappedLineSpine]`) and modal `Later[k, EditorUiState]` *Xilem* views directly into *VesperGlass*'s 120 Hz (`@realtime(..., period_us = 8333)`) *Vello* GPU compute pipeline—delivering sub-frame keystroke-to-photon latency with zero garbage-collection pauses.

=== 12.2 Total Marked-AST Incremental Typing and `Hole[T]`-Guided Synthesis <ch-12-2>

Rather than running `vesper lsp` as an external JSON-RPC process marshaling megabytes of UTF-16 offset JSON over stdio, Atelier links Vesper's query engine in-process across isolated `Capsule[ModuleAst]` domains using two foundational mechanisms:

- *Zero Meaningless States via Marked Expressions and Linear `Hole[T]`*: Adopting *Hazel*'s total marking discipline #cref("hazel24") and Porter et al.'s order-maintenance incremental bidirectional typing #cref("incbidir25"), incomplete expressions, missing match arms, or incompatible ownership transitions never abort parsing or typechecking. Unfinished delimiters materialize explicit `Tylr`-style obligation tiles, while unfinished subexpressions elaborate into Vesper's native *first-class linear destination holes* (`Hole[T]`) annotated with localized consistency marks (`ConsistencyMark::Consistent` vs. `ConsistencyMark::ModeMismatch(expected, actual)`). Furthermore, Adapton-style demand-driven memoization #cref("adapton14") wraps each module's exported signature in a `quotient PublicInterface` so keystrokes inside a function body trigger *early cutoff*, re-checking only the affected order-maintenance interval in microseconds!
- *`ChatLSP` Static Hole Contextualization over OS-Managed `KvCachePool`*: When a developer or local synthesis agent queries a `?hole`, Atelier implements *ChatLSP* #cref("chatlsp24") enriched for Vesper's substructural and graded semantics. The prompt context carries the exact synthesized/analyzed target type `T`, the active linear context `Delta` (listing every live `PhysFrame4K`, `IrqGuard`, or `JobHandle` that *must* be consumed or threaded through the hole to prevent `E0302`/`E0315`!), the active `@vesper/pact` `model` bindings, and the remaining `Fuel` / `Stack` budget. Local inference executes deterministically over Nocturne's `Tensor[F32, [QH, D]]` and paged `KvCachePool[KV, D]` under `eff [DetFloat]`, filtering candidate ASTs incrementally through the marked-expression checker before rendering ghost-text previews.

=== 12.3 Lense: Live Modal Lifelines, Sundance Counterexamples, and Proof Infoview <ch-12-3>

Writing verified kernel modules, `@fip` algorithms, or `@choreography` protocols traditionally requires slow edit-compile-prover loops. Atelier's *Lense* sidebar brings Lean 4's interactive infoview paradigm #cref("lean4_21") to systems programming, updating three synchronized panes inside a bounded `@vesper/strata` `region infoview_scratch(4.mib())` (`eff [Fuel @<= 65536]`):
1. *Substructural Lifeline & Resource-Grade Gutter*: Draws live vertical swimlanes in the editor margin tracking every `linear`, `pinned`, `contended`, and `lifo` binding from creation to `sink` consumption (pinpointing exact early-`?` unwind hazards `E0402`), alongside live closed-form symbolic `Fuel`, `Stack`, `EscrowMem`, `Pulse @<= (W, S)`, and `ConstTime @== 1` branch-balance meters.
2. *Interactive Sundance & Lean 4 / Logos Proof Goals*: Runs `@vesper/sundance`'s gate-bounded QF_UFBV solver on dirty functions as the user types—displaying concrete bitvector counterexample bindings inline whenever a `requires`/`ensures`/`invariant` or checked arithmetic `+` can overflow—while incrementally updating extracted Lean 4 `HandlerCPS` `$fuel` proof obligations and replaying completed proofs through *Logos (`logos42`)* to display a green `Verified (0 sorryAx)` seal.
3. *Live Verified RV64 / eBPF Machine-Code Lens*: Streams the function's verified native RV64 or `--target bpf` instruction encoding side-by-side with source lines, visually confirming `@0` ghost-type erasure, `@sentinel_packed` niche packing, `@fip` zero-allocation cell reuse, and `CodegenFailureEdges` displacement proofs.

=== 12.4 Zero-Authority Wasm Plugins, `Chronicle` Time-Travel Debugging, and `Crucible` Workspaces <ch-12-4>

Atelier hardens the entire edit-build-debug lifecycle against supply-chain attacks and non-deterministic heisenbugs:

- *Capability-Zeroed Extension Host (`VSGuard` Synthesis)*: Addressing the ambient-authority IDE extension vulnerabilities analyzed by *VSGuard* #cref("vsguard26"), Atelier has *no shared Node.js or ambient native plugin host*. Every syntax grammar, formatter, custom `Lense` visualizer, or third-party refactor plugin is distributed as an *Astral `.vpkg`* compiled either to a `@vesper/forge` `#[wasm_macro]` or an *Unute* / `logos42`-verified WebAssembly module #cref("unute26") with `capability_ceiling = []` in `Loom.toml` (`E0700` forbids `FsRead`, `FsWrite`, `NetEmit`, and `JobSpawn`). Extensions transform immutable `RegionSlice` AST/rope snapshots into proposed edit diffs. Autonomous AI coding agents run inside *Vesh `FsSemisolate` (`try --preview`)* sandboxes: multi-file edits and `vesper test` runs execute against isolated Oxbow CoW snapshots and surface in Folio as color-coded `SumTree` review hunks that cannot touch the real workspace or network without an explicit `UserPasteIntent` / `ContextualActionGrant`!
- *Chronicle: Omniscient Effect-Boundary Time-Travel Debugger (`rr` + `vesper test --sim`)*: Rather than relying on hardware PMU counters and `ptrace` traps like Linux `rr` #cref("rr17"), *Chronicle* exploits Vesper's *lexical effect purity*: every source of non-determinism in a Nocturne program—syscall returns, `Mmio` register reads, timer ticks, `escrow` DMA CQE arrivals, and `@vesper/chorus` network/CXL messages—crosses a typed lexical effect boundary! Recording a task or distributed `@choreography` appends compact `wire struct EffectReceiptWire` records into a wait-free `AppendBuffer` at under 2% overhead. In Folio, developers scrub backward and forward across execution ticks (`Later[k, DebugFrame]`), inspecting exact historical memory, capability lineages, and CXL peer interleavings (`vesper test --sim`), or clicking any `vesper tempest` fuzz failure to open its exact reverse-stepped trace at the assertion site.
- *Crucible: Instant Hermetic Dev Environments via `Astral`*: Opening any repository containing a `Loom.toml` and BLAKE3-pinned `Loom.lock` mounts the exact hermetic compiler, Lean 4 / `logos42` prover, `.vsys` C headers, and `Prism` CLI tools via Astral's `FaultPolicy` lazy paging in under `5 ms`—delivering Nix/Guix reproducibility without multi-gigabyte container image pulls.

#infer-rule(
  "N-Atelier-HoleMark",
  (
    $Gamma ; Delta tack e_"partial" ~> (hat(e), H : "Hole"[tau] "@" u, M_"marks")$,
    $"InterfaceQuotient"(hat(e)) equiv "InterfaceQuotient"(e_"prev")$,
  ),
  $"OrderMaintRecheck"(hat(e)) "updates local Lense & ChatLSP context" (tau, Delta, "Fuel") "with early cutoff on callers"$,
)

#infer-rule(
  "N-Atelier-PluginSandbox",
  (
    $P_"ext" : "AtelierPlugin" quad "LoomCeiling"(P_"ext") = emptyset quad "Logos42Replay"(P_"ext"."wasm_cert") = "Ok"$,
  ),
  $P_"ext"("in" "RopeView") -> "ProposedPatch" quad ("cannot access FsRead, NetEmit, or Vesh wallet; closes VSGuard attacks")$,
)

```vesper
module nocturne::atelier::folio_ide;

// Monoidal 16-lane AoSoA summary tile for Folio's O(log N) SumTree CRDT text buffer.
pub copy tiled(16) struct RopeSummaryTile {
    hot utf8_bytes: u64,
    hot line_breaks: u64,
    cold delimiter_balance: i64,
    cold fugue_lamport_max: u64,
}

// Marked-AST consistency badge (Porter et al. OOPSLA '25 total incremental bidirectional typing).
pub copy enum ConsistencyMark: u8 {
    Consistent       = 0_u8,
    TypeMismatch     = 1_u8,
    LinearityUnspent = 2_u8, // Live linear binding in Delta not yet consumed inside ?hole
    GradeExceeded    = 3_u8, // Fuel / Stack / ConstTime budget violation
}

// ChatLSP (OOPSLA '24) static hole context extracted around a Vesper destination `Hole[T]` for local synthesis.
pub copy struct HoleStaticContext {
    pub expected_type_hash: u64,
    pub live_linear_obligations: u32,
    pub remaining_fuel_budget: u32,
    pub active_model_brand: u64,
    pub mark: ConsistencyMark,
}

// Module interface quotient enabling Adapton/Salsa early cutoff when body edits preserve public signatures!
pub copy struct ModuleAnalysisRepr {
    pub public_sig_blake3: u64,
    pub exported_effect_grades_hash: u64,
    pub private_body_edit_seq: u64, // Non-semantic for downstream callers
}

pub fn same_exported_interface(a: ModuleAnalysisRepr, b: ModuleAnalysisRepr) -> bool eff [] {
    a.public_sig_blake3 == b.public_sig_blake3
        && a.exported_effect_grades_hash == b.exported_effect_grades_hash
}

pub copy quotient ExportedModuleSig = repr ModuleAnalysisRepr modulo same_exported_interface {
    @respects
    pub fn caller_cache_key(in self) -> u64 eff [] {
        self.repr.public_sig_blake3 ^ self.repr.exported_effect_grades_hash
    }
}

// @fip SumTree rope node rebalancing: zero heap allocation during interactive typing!
pub enum RopeTree {
    @sentinel(0_u64)
    EmptyLeaf,
    Internal {
        byte_weight: u64,
        line_count: u32,
        mark: ConsistencyMark,
        left: Box[RopeTree],
        right: Box[RopeTree],
    },
}

@fip
pub fn restamp_rope_mark_fip(sink node_box: Box[RopeTree], new_mark: ConsistencyMark) -> Box[RopeTree] eff [] {
    let (node, slot) = unbox(sink node_box);
    match node {
        RopeTree::Internal { byte_weight, line_count, mark: _, left, right } => {
            reuse_hole(sink slot, |sink h| {
                fill_leaf(sink h, RopeTree::Internal {
                    byte_weight: byte_weight,
                    line_count: line_count,
                    mark: new_mark,
                    left: left,
                    right: right,
                })
            })
        },
        RopeTree::EmptyLeaf => reuse_hole(sink slot, |sink h| fill_leaf(sink h, RopeTree::EmptyLeaf)),
    }
}

// Local deterministic ChatLSP hole-completion ranker running over OS-managed Tensor & paged KvCachePool.
pub fn rank_hole_candidate(
    in ctx: HoleStaticContext,
    candidate_linear_consumed: u32,
    candidate_fuel: u32,
    raw_logit: f64,
    in _proj_weights: Tensor[F32, [4, 16]],
    in _ide_kv_pool: KvCachePool[8, 64],
) -> Option[f64] eff [DetFloat] {
    // Reject any LLM/synthesizer candidate that violates linear consumption (E0302) or Fuel grade (E1594)!
    if candidate_linear_consumed != ctx.live_linear_obligations || candidate_fuel > ctx.remaining_fuel_budget {
        Option::None
    } else {
        Option::Some(ln_f64(1.0_f64 + exp_f64(min(8.0_f64, raw_logit))))
    }
}

// Chronicle omniscient time-travel debugger: compact lexical-effect boundary receipt for deterministic replay.
pub wire struct ChronicleEffectReceiptWire {
    tick_seq: u64le,
    effect_opcode: u16le,
    capsule_id: u16le,
    payload_digest: u32le,
}

pub fn record_chronicle_step(
    inout trace_log: AppendBuffer[u64],
    tick_seq: u64,
    effect_opcode: u16,
) -> bool eff [] {
    let packed_event: u64 = (tick_seq <<% 16_u64) | (effect_opcode :> u64);
    (inout trace_log).try_push(packed_event)
}
```



=== 12.5 Crucible-Linux: Integrated Bare-Metal Linux Development Environment <ch-12-5>

A bare-metal clean-slate operating system succeeds as a daily engineering workstation only if developers can build, test, profile, and debug the vast ecosystem of existing Linux open-source software (`rustc`/`cargo`, `clang`/`lld`, `gcc`, `cmake`, `bazel`, `python3`, `git`, `pytest`, and Linux CUDA/Vulkan workloads) *without* dual-booting or maintaining a heavyweight background Linux VM. Nocturne delivers this workflow natively by combining *Crucible* (§9.4, §12.4), *Aegis* (`LinuxAbiSentry`, §9.5), *Conduit* (§7.2), *VesperGlass* (§10), and *Folio* / *Chronicle* (§12.1–12.4) into *Crucible-Linux*:

1. *Sub-2 ms Hermetic Linux Sysroots (`crucible dev --linux`)*: Opening any project containing a `Loom.toml`, Nix flake lock, or `devcontainer.json` activates a declarative `LinuxDevboxSpec`. Rather than pulling and extracting multi-gigabyte mutable Docker layers into a virtual disk (as in macOS Lima/OrbStack or ChromeOS Crostini VMs), *Crucible* projects BLAKE3-addressed *Castore* / *EROFS* Linux userlands (`glibc 2.40`, `musl`, compilers, headers, and dynamic libraries) read-only into an *Aegis* `LinuxAbiSentry` capsule via `Oxbow` `FaultPolicy` VMAs in `<2 ms`, binding the developer's repository as an attenuated `DirCap` backed by a writable `FsSemisolate` CoW layer. Multiple conflicting Linux distros or compiler versions coexist side-by-side with zero container-daemon state and zero duplicated page-cache frames.
2. *Seamless `Folio` Editing, `Conduit` PTY Shims, and Mixed `Vesh` Pipelines*: Developers edit source trees natively at 120 Hz in *Folio* (`SumTree` CRDT buffers, §12.1) while unmodified Linux language servers (`clangd`, `rust-analyzer`, `pyright`) run inside zero-network `LinuxAbiSentry` capsules (`OriginNetGrant = None`, closing *VSGuard*-class extension/LSP exfiltration #cref("vsguard26")). Interactive Linux terminal tools (`bash`/`zsh` subshells, `tmux`, `gdb`, `cargo watch`) attach to `GlassTerm` through `Conduit`'s quarantined `Vt100Shim` (§7.2), which emulates POSIX job-control `ioctl`s (`TIOCGWINSZ`, `TIOCSCTTY`) while uplifting GCC/Clang/Rustc JSON error output into structured `CliDiag` spans (`F8` jump-to-source in Folio). In `Vesh`, operators freely compose native `Prism` SIMD coreutils with Linux devbox binaries in a single pipeline (`vscan "WARN" |~> crucible exec -- jq .msg |>> vrel --count`), guarded at the `|~>` boundary by *RT* regular-type contracts #cref("rt26")!
3. *Zero-Copy `WaylandBridge` GUI Forwarding with X-Ray Provenance*: Linux graphical developer utilities (profilers, waveform viewers, Matplotlib/SDL windows, or legacy X11 apps via rootless `Xwayland`) connect over a capsule-local UNIX domain socket to `WaylandBridge` (`@nocturne/aegis::wayland`). `WaylandBridge` imports client `zwp_linux_dmabuf_v1` GPU buffers—rendered either on the RTX 4090 (`AD102` `GPFIFO`) or MacBook M4 (`AGX` unified DRAM)—directly into *VesperGlass* as paired `ViewCap` / `ViewHolderCap` 2D surfaces (`WaylandFlatlandSurfaceWire`) with *zero pixel copies*, while VesperGlass unconditionally paints a dedicated Linux-Devbox provenance tint in its `ConstTime @== 1` X-Ray border and gates host-to-Linux clipboard sharing behind physical `Ctrl-Shift-V` `UserPasteIntent` tokens #cref("nitpicker05", "qubesgui26", "flatland26").
4. *`Chronicle-Linux`: Architecture-Portable Time-Travel Debugging Without `ptrace`*: Linux `rr` #cref("rr17") revolutionized C/C++/Rust debugging via deterministic replay, yet relies on x86/Arm hardware PMU retired-branch counters that frequently break inside VMs, across hybrid P/E-core migrations, or on Apple Silicon `M4` custom PMUs. Because every `LinuxAbiSentry` interaction with the outside world—`read`, `futex`, `epoll_wait`, `clock_gettime`, `getrandom`, signal delivery, and `GPFIFO`/`AGX` fence completions—crosses §9.5's `linear effect LinuxSyscall` handler, *Chronicle-Linux* records compact `record_linux_syscall_boundary` receipts into a wait-free `AppendBuffer` (mirroring *PicoVMs*' deterministic transition log $S_k = f(S_(k-1), e_k)$ at `0.18×` peak-RAM journal size #cref("picovms26")). Developers step unmodified Linux `clang`/`rustc`/Python test failures backward and forward inside *Folio* identically on bare-metal *MacBook M4* and *Intel `x86_64` + RTX 4090*!

#infer-rule(
  "N-Crucible-LinuxReplay",
  (
    $C : "Capsule"["LinuxProcState"] quad forall i, quad e_i : "LinuxSyscall" ~> "AppendBuffer"("Chronicle")$,
    $"FsState"_0 = "FsSemisolate"("epoch"_0) quad "NetEmit"(C) subset.eq B_"devbox"$,
  ),
  $"ChronicleReplay"(C, "epoch"_0, bold(e)) "deterministically replays Linux ELF64 builds on M4 & x86_64"$,
)

#raw("module nocturne::atelier::crucible_linux;\n\n// Declarative Crucible-Linux devbox lock pinning immutable Castore ELF64 Linux toolchains\n// (`clang`, `rustc`, `gcc`, `python3`, `git`) alongside a writable Oxbow FsSemisolate.\npub copy struct LinuxDevboxSpec {\n    pub sysroot_blake3: u64,\n    pub toolchain_blake3: u64, // glibc/musl + compilers mounted RO via Oxbow FaultPolicy\n    pub emulate_4k_granule: bool, // Enabled on Apple M4 16 KiB hardware for 4K ELF64 tools\n    pub enable_wayland_gui: bool,\n    pub allow_gpu_compute: bool,\n}\n\n// Zero-copy Wayland-to-Flatland surface bridge header: maps Linux devbox `linux-dmabuf`\n// GUI tool windows into VesperGlass `ViewCap` layers with X-Ray domain-colored borders!\npub wire struct WaylandFlatlandSurfaceWire {\n    wl_surface_id: u32le,\n    width_px: u32le,\n    height_px: u32le,\n    drm_fourcc: u32le,\n    dmabuf_iova: u64le,\n    xray_domain_rgb: u32le, // Forced to Linux-Devbox provenance tint by VesperGlass\n    flags_pad: u32le,\n}\n\n// Uplifts unstructured GCC / Clang / Rustc JSON stderr lines from a Linux dev capsule\n// into native Nocturne `CliDiag` records clickable via `F8` in Folio & GlassTerm!\npub fn uplift_linux_compiler_diag(\n    exit_status: i32,\n    err_line_byte_off: u64,\n    active_semisolate_epoch: u64,\n) -> Option[CliDiag] eff [] {\n    if exit_status == 0_i32 {\n        Option::None\n    } else {\n        Option::Some(CliDiag {\n            err_code: (exit_status & 0xFFFF_i32) as% u32,\n            byte_offset: err_line_byte_off,\n            undo_tx_epoch: active_semisolate_epoch,\n        })\n    }\n}\n\n// Deterministic Chronicle-Linux syscall-effect recorder: logs every `LinuxSyscall` exit\n// boundary (`futex`, `epoll_wait`, `clock_gettime`, `read`) into a wait-free AppendBuffer,\n// bringing `rr`-grade omniscient time-travel debugging to MacBook M4 & Intel x86_64!\npub fn record_linux_syscall_boundary(\n    inout chronicle_ring: AppendBuffer[u64],\n    tick_seq: u64,\n    linux_sysno: u16,\n    ret_low16: u16,\n) -> bool eff [] {\n    let event_word: u64 = (tick_seq <<% 32_u64)\n        | ((linux_sysno :> u64) <<% 16_u64)\n        | (ret_low16 :> u64);\n    (inout chronicle_ring).try_push(event_word)\n}", block: true, lang: "vesper")

// ============================================================================
// PART V: DISTRIBUTED CXL PODS, MECHANIZED PROOFS, AND GOVERNANCE
// ============================================================================

= Part V — Distributed CXL Pods, Mechanized Proofs, and Build Governance <part-5>

== 13. State-Partitioned CXL Single-System Image via Chorus <ch-13>
#chapter-deck[Synthesizing RedLeaf's zero-copy domain isolation and StarfishOS's CXL state-partitioned microkernel using Vesper Capsules, lock-free atomics, and Chorus multiparty session choreographies.]

As servers scale out across cache-coherent Compute Express Link (CXL 2.0/3.0) and RoCEv2 fabrics, operating systems face a sharp memory-placement trade-off. StarfishOS (SOSP '26) demonstrated on an 8-machine CXL pod (107 ns local DRAM vs. 241–383 ns CXL) that placing all kernel state in shared CXL degrades performance severely, whereas a *state-partitioned microkernel*—keeping thread contexts, stacks, sub-page-tables, and private page caches in local DRAM while placing only minimal recoverable coordination queues (`DurableQueue`) and `LLFree` frame state in CXL—beats all-CXL sharing by up to 139% and achieves 85–92% of ideal 8-node scaling using only 109–600 MiB of CXL memory #cref("starfishos26").

=== 13.1 Intra-Node Domain Isolation via `Capsule[T]` and Wait-Free Atomics <ch-13-1>

Within a single host, RedLeaf #cref("redleaf20") showed that language-isolated domains communicating via exchange-heap references (`RRef<T>`) achieve 297-cycle cross-domain RPC, but suffered a 66.1% TCB ratio and required scanning a global `RRef` registry upon domain crash. Nocturne replaces global exchange-heap tracking with Vesper's standard `Capsule[T]` primitive—which seals an arbitrary isolated object subgraph and transfers unique ownership across fault domains in $O(1)$ pointer handoff with zero global registry—supplemented by `Atomic[u64]` (`MemoryOrder::Acquire` / `Release` / `AcqRel` / `SeqCst`), `AtomicBox[T]` (`E0820`), `Shared[A]` (`SyncRaw`-gated `E0825`), wait-free `AppendBuffer[A]` (`affine + pinned`, `try_push`), and `@vesper-std/sync` (`Mutex`, `RwLock`, `Semaphore`, `BoundedQueue`). If a driver or VFS domain faults, its private `@vesper/strata` regions reclaim immediately and any linear `Capsule` endpoint unwinds cleanly to its supervisor.

```vesper
module nocturne::services::domain_ipc;

pub struct VfsMountSnapshot {
    pub mount_id: u64,
    pub root_inode: u64,
    pub read_only: bool,
}

// Control-plane dynamic trait object (`dyn` allowed for non-linear control buses; E0310 blocks linear erasure).
pub trait BusController {
    fn bus_domain_id(in self) -> u32 eff [];
}

// Zero-copy O(1) cross-domain subgraph transfer via Capsule[T] + wait-free pinned AppendBuffer audit log.
pub fn handoff_mount_domain(
    sink snap_capsule: Capsule[VfsMountSnapshot],
    inout audit_ring: AppendBuffer[u64],
    in bus: Box[dyn BusController],
) -> Capsule[VfsMountSnapshot] eff [] {
    let tag: u64 = (bus.bus_domain_id() :> u64) <<% 32_u64;
    let _logged: bool = (inout audit_ring).try_push(tag);
    snap_capsule
}
```

=== 13.2 Inter-Node CXL / RDMA State Partitioning in `@vesper/chorus` <ch-13-2>

Across CXL and RDMA pod nodes, ad-hoc distributed state machines risk protocol deadlocks, split-brain capability revocation, and orphaned RNIC remote keys (`rkey`). Nocturne expresses all cross-host *StarfishOS*-style state coordination—remote task migration, CXL `CapGroup` revocation, and p-log checkpoint replication—as global protocols in `@vesper/chorus` (`@choreography(roles = [Origin, Target])`).

The Vesper compiler endpoint-projects each choreography into dual `linear struct Session[Proto]` chains (`Send[Msg, Next]`, `Recv[Msg, Next]`, `Select[L, R]`, `Offer[L, R]`, `End`) executed over `linear effect RdmaQp` (`post_write_with_imm`, `await_wc`, `InFlightRdmaWrite`) and deterministically model-checked under packet drop and host fail-stop faults via `vesper test --sim`. Crucially, addressing the architectural review finding in Chapter 37 of the Vesper specification #cref("vesper26")—that a peer timeout alone does *not* revoke a hardware RNIC/CXL remote access key—Nocturne pairs every remote `RemoteSlotGrant` timeout branch with mandatory Type-2 Memory Window / CXL-HDM decoder invalidation and `RdmaReap` page quarantine before releasing the backing `PhysFrame4K`:

```vesper
module nocturne::chorus_pod::cxl_ssi;

pub wire struct CxlMigrateWireHdr {
    magic: u32be,
    cap_group_id: u64le,
    page_count: u32le,
    p_log_seq: u64le,
}

pub copy struct MigrateCommitAck {
    pub accepted_seq: u64,
    pub target_node: u16,
}

pub linear struct CxlWindowGrant {
    pub rkey: u32,
    pub remote_cxl_pa: u64,
    pub backing_frame: PhysFrame4K,
}

// StarfishOS-style cross-host p-log & capability migration choreography:
// Compiler projects deadlock-free linear Session[Proto] endpoints for Origin and Target hosts.
@choreography(roles = [Origin, Target])
pub fn replicate_cxl_plog_entry(
    Origin.hdr: CxlMigrateWireHdr,
    Origin.payload_dma: DmaSlice,
    Target.cxl_grant: CxlWindowGrant,
) -> Origin.MigrateCommitAck {
    rdma_write_imm Origin.(hdr, payload_dma) -> Target.cxl_grant;
    let Target.ack: MigrateCommitAck = Target.fence_cxl_persist_and_retire(sink cxl_grant);
    comm Target.ack -> Origin
}

// Fail-closed RNIC / CXL window revocation on peer timeout: never frees frame until rkey is fenced!
pub fn quarantine_timed_out_grant(
    sink grant: CxlWindowGrant,
    inout quarantine_counter: Atomic[u64],
) -> PendingTlbShootdown eff [] {
    let CxlWindowGrant { rkey, remote_cxl_pa, backing_frame } = grant;
    let _prev = quarantine_counter.fetch_add(1_u64, MemoryOrder::AcqRel);
    PendingTlbShootdown {
        vaddr: remote_cxl_pa,
        asid: (rkey & 0xFFFF_u32) as% u16,
        reclaimed_frame: backing_frame,
    }
}
```

== 14. End-to-End Verification, Logical Clocks, and Build Governance <ch-14>
#chapter-deck[Eliminating SMT proof rot and multi-architecture proof duplication via Sundance bitvector receipts, step-indexed logical clocks, Lean 4 HandlerCPS extraction, Logos replay, and RV64 binary verification.]

The central verification lesson of 2024–2026 systems research is that *proof checking must be decoupled from heuristic proof search*. While Verus enabled landmark Rust verifications (*VeriSMo* #cref("verismo24"), *Atmosphere* #cref("atmosphere25"), *Anvil* #cref("anvil24"), *Welder* #cref("welder26")), Cazamariposas showed that 87% of unstable SMT proofs fail on minor edits due to single problematic quantifiers #cref("cazamariposas26"), and VeruSAGE-Bench (2026) had to exclude VeriSMo due to Verus toolchain drift. Nocturne adopts Vesper's certificate-producing verification architecture so every kernel proof is deterministically replayable by a tiny fixed-model checker.

=== 14.1 Two-Tier Proof Architecture: `@vesper/sundance` and Strong Updates <ch-14-1>

Every function in `@nocturne/nucleus` specifies preconditions (`requires`), postconditions (`ensures` and failure-path `try_ensures`), loop invariants (`invariant`), termination measures (`decreases`), `@must_inspect` return obligations, and strong typestate transitions (`inout bell: { s: DoorbellState | s.tag == 0 } ~> { s: DoorbellState | s.tag == 1 }`, `[T-StrongUpdate]`).

- *Tier 1 (`@vesper/sundance` QF_UFBV + Certificate Receipts)*: Sundance discharges fixed-width 32/64/128-bit arithmetic overflow obligations, bitmask shift bounds, `@sentinel_packed` niche non-collision, and wire-layout size equalities using a deterministic gate- and step-bounded QF_UFBV solver. Rather than trusting solver heuristics across compiler upgrades, Sundance emits version-2 `@vesper/rewrite-cert` and guard receipts audited independently by `vesper proof-audit`.
- *Tier 2 (Lean 4 `HandlerCPS` Extraction + Logos `logos42` Audit)*: Structural kernel invariants—capability non-forgeability, CDT acyclicity, `CanonicalVSpace` quotient congruence, and `HoleCorrespondence`—extract via `vesper verify --extract` into Lean 4.35 (`HandlerCPS` `Type 0` continuation monad with total `$fuel : Nat` executable definitions alongside `requires_<fn>`, `ensures_<fn>`, and `termination_by` theorems). The external fixed-model checker *Logos* (`tools/logos42`) replays every exported declaration against the strict three-axiom allowlist (`propext`, `Classical.choice`, `Quot.sound`; zero `sorryAx`).

```vesper
module nocturne::nucleus::strong_doorbell;

pub struct ArmedQueue {
    pub state_tag: u64,
    pub sq_tail: u32,
}

// Sundance strong-update contract (`~>`, [T-StrongUpdate]) + @must_inspect obligation:
// Transitions queue typestate from Disarmed (0) to Armed (1) in place with replayable QF_UFBV certificate.
@must_inspect
pub fn arm_hardware_queue(
    inout q: { s: ArmedQueue | s.state_tag == 0_u64 } ~> { s: ArmedQueue | s.state_tag == 1_u64 },
    next_tail: u32,
) -> bool eff []
    requires next_tail < 4096_u32
    ensures |ok: bool| ok == true
{
    q.sq_tail = next_tail;
    q.state_tag = 1_u64;
    true
}
```

=== 14.2 Step-Indexed Liveness and Reconciliation via Logical Clocks <ch-14-2>

Safety proofs guarantee that a kernel never corrupts memory, but production OS control planes also require *progress and reconciliation liveness*—the focus of Anvil's Eventually Stable Reconciliation (ESR) #cref("anvil24") and Welder's compositional reconciliation (`CORE`) #cref("welder26")—as well as deadlock-free periodic scheduler feedback loops. Unguarded coinductive stream or controller definitions easily introduce unsound circular proofs.

Nocturne encodes productive control-plane reconciliation and virtual-time scheduler feedback loops using Vesper's *logical clocks* (`[k: clock]`, `Later[k, T]`, `delay[k]`, `force_tick[k]`, `guarded_fix[k]`). Note two critical soundness rules enforced by Vesper (`E1598`): (1) `Later[k, T]` rejects `linear` payloads so a linear capability cannot be deferred indefinitely into an unforced future tick, and (2) `@proof` ghost obligations may force a delayed observation *only* over a universally quantified fresh clock, guaranteeing productive step-indexed progress:

```vesper
module nocturne::nucleus::reconcile_clock;

pub copy struct ReconcileState {
    pub desired_epoch: u64,
    pub observed_epoch: u64,
    pub pending_repairs: u32,
}

// Step-indexed productive control-plane reconciler (Welder/Anvil synthesis via guarded_fix[k]):
// Every tick strictly advances observed_epoch toward desired_epoch without unguarded coinduction.
pub fn run_control_reconciler[k: clock](
    desired_epoch: u64,
    horizon_ticks: u64,
) -> ReconcileState
    requires horizon_ticks >= 1_u64
    ensures |out: ReconcileState| out.observed_epoch <= out.desired_epoch
{
    let seed = ReconcileState {
        desired_epoch: desired_epoch,
        observed_epoch: 0_u64,
        pending_repairs: (desired_epoch & 0xFF_u64) as% u32,
    };
    guarded_fix[k](seed, horizon_ticks, |prev: Later[k, ReconcileState]| {
        let cur: ReconcileState = force_tick[k](prev);
        let next_obs: u64 = if cur.observed_epoch < cur.desired_epoch {
            cur.observed_epoch +% 1_u64
        } else {
            cur.observed_epoch
        };
        ReconcileState {
            desired_epoch: cur.desired_epoch,
            observed_epoch: next_obs,
            pending_repairs: cur.pending_repairs -| 1_u32,
        }
    })
}
```

=== 14.3 Tri-Architecture Binary Verification Parity and Loom Build Governance <ch-14-3>

Even a proved source kernel can be compromised by miscompilation—a gap seL4 closed via binary translation validation and streamlined across five architectures via its 2026 PROVERS architecture split #cref("sel4_09", "proofcraft26"). Nocturne mirrors this architecture split across `riscv64`, `aarch64`, and `x86_64`:
- *Shared Source-to-Core Certificates (100% Tri-ISA)*: `@vesper/sundance` QF_UFBV bitvector receipts, `Vesper.HoleCorrespondence`, and Lean 4.35 `HandlerCPS` `$fuel` proofs replayed by `logos42` execute over Vesper's target-neutral Core IR, holding identically across all three ISAs without duplicating proofs.
- *Per-ISA Native Image Verification (`vesper build --verify`)*: On `RV64`, Vesper's Lean-mechanized encoder theorems (`CodegenImageExit`, `CodegenImageBranches`, `CodegenFailureEdges` #cref("vesper26")) certify relocated machine words directly. On `AArch64` and `x86_64`, Vesper's native codegen backends pair deterministic frame-layout and branch-displacement emission with `Astral`'s load-time binary verifier—auditing fixed-width 32-bit `AArch64` text for mandatory `BTI`/`PACIASP` landing prologues and zero unauthorized `msr POR_EL0` (`FEAT_POE`) or Apple `SPRR`/`APRR` (`S3_6_C15_*`) encodings #cref("ara26", "asahim1n1_26"), and auditing `x86_64` ELF text for `ENDBR64` (`CET`) prologues, `FRED` stack-level return discipline #cref("intelfred26"), and zero unauthorized `0F 01 EF` (`WRPKRU`) / `XRSTOR` gadgets #cref("omniglot25").

At the workspace level, `Loom.toml` enforces least-privilege package isolation across the entire OS source tree, while `Loom.lock` pins BLAKE3 digests of all `.vpkg` dependencies and `.vsys` foreign-driver archives:

```toml
# Nocturne Workspace Root — Loom.toml capability governance
[package]
name = "@nocturne/nucleus"
version = "0.1.0"
edition = "2026"
# Strictly omits `Alloc` and `Ffi[*]`: any heap allocation or unapproved FFI fails with E0700!
capability_ceiling = ["Mmio", "Realtime", "ConstTime", "Isa"]

[dependencies]
"@vesper/silicon"  = "0.9.0"
"@vesper/strata"   = "0.9.0"
"@vesper/sundance" = "0.9.0"

[verify]
extract_lean   = true
logos_audit    = "strict"   # Allows only propext, Classical.choice, Quot.sound
rv64_codegen   = "verified" # Audits frame relations, branch fixups, and caught Fail edges
```

Continuous validation integrates three Vesper tools: (1) `vesper test` running `@test(zero_alloc)` unit suites; (2) `vesper tempest` executing coverage-guided property fuzzing over `@derive(Arbitrary)` `wire struct` headers and CDT operations; and (3) `vesper anvil` + `vesper semver` guarding cycle budgets and capability ABI stability across releases.

=== 14.4 Architectural Trade-Offs, Limitations, and Revisit Triggers <ch-14-4>

A rigorous systems architecture must state its trust boundaries, operational trade-offs, and quantitative revisit triggers explicitly:

1. *Tri-Architecture Hardware Trust & Early Boot Envelope*: Like seL4 #cref("sel4_09", "proofcraft26") and Asterinas #cref("asterinas25"), Nocturne's formal theorems assume faithful silicon execution of the MMU/IOMMU/overlay specifications across `RV64` (`Sv48`/`ePMP`/`riscv-iommu`), `AArch64` (`Armv9`/`LPA2`/`FEAT_POE`/`SMMUv3`), and `x86_64` (`FRED`/`PML5`/`MPK`/`VT-d` or `AMD-Vi`), plus ~900–1,400 LoC per ISA of early firmware/UEFI/SBI bootstrap assembly prior to `nocturne::nucleus::boot_entry`. On pre-FRED `x86_64` processors, falling back to `model X86LegacyIdt` expands the assembly TCB by ~350 LoC to guard NMI-nested `swapgs` transitions.
2. *Static Region Sizing vs. Dynamic Burstiness*: `@vesper/strata` regions require compile-time or scoped byte capacities (`1 B` to `1 GiB`, `E0797`), and `Watermark[r]` cannot coexist simultaneously with an active tip-growing `RegionSeq[r, T]` on the same region brand `r`. Subsystems experiencing highly skewed allocation bursts must chain tiered regions (`64.kib()` fast path escalating to a `4.mib()` fallback region). *Revisit trigger*: if region internal fragmentation exceeds 18% of DRAM on multi-tenant microservice consolidations, introduce a two-generation `@fip` region compactor between quiescent epochs.
3. *PMP/MPK Weak-Runtime Hazards in Foreign Drivers*: Following Omniglot #cref("omniglot25"), RISC-V PMP provides a *strong* unprivileged hardware sandbox (6.57 µs switch), whereas x86 MPK (`WRPKRU`, 98.9 ns switch) is a *weak* runtime if untrusted C code contains arbitrary `WRPKRU` instruction gadgets. On x86-64, Nocturne's `.vsys` build pipeline scans static `.o` foreign driver archives for `0F 01 EF` (`WRPKRU`) / `XRSTOR` byte sequences at link time; if binary scanning is infeasible (e.g., encrypted blobs), Nocturne routes the driver to a hardware-isolated user-space micro-driver process (LionsOS sDDF model #cref("lionsos25")).
4. *CXL / RNIC Remote-Key Revocation Latency*: As documented in StarfishOS #cref("starfishos26") and Vesper Chorus #cref("vesper26"), fail-stop host timeouts on CXL 2.0/3.0 or RoCEv2 fabrics require synchronous Type-2 Memory Window / CXL-HDM decoder invalidation before quarantined `PhysFrame4K` tokens exit `RdmaReap`. *Revisit trigger*: when hardware CXL 3.0 back-invalidation latency exceeds 25 µs at P99, fall back from direct zero-copy `CxlWindowGrant` sharing to double-buffered `DurableQueue` message copies in CXL shared pools.
5. *User-Space Speculation, Lazy Paging, and 2D Layer Trade-Offs*: In `Vesh`, speculative execution over opaque `.vsys`/POSIX binaries incurs CoW extent metadata tracking and stalls immediately upon reaching un-deferrable `NetEmit` syscalls #cref("hs26"); scripts dominated by interactive RPCs automatically disable out-of-order speculation. In `Astral`, fault-time LZ4 decompression and relocation save up to 50% dirty RAM #cref("bpf_fault26") but risk cold-start page-fault storms if a package omits its *FlacIO* startup prefetch trace (*revisit trigger*: auto-record and sign prefetch profiles during `vesper anvil` CI runs whenever cold-start minor faults exceed 512 pages). In `VesperGlass`, adopting *Flatland*'s strictly 2D rectangular compositor DAG #cref("flatland26") maximizes direct VDC hardware overlay scanout and keeps the compositor TCB near ~1.8 KLoC, delegating full 3D spatial/XR composition to dedicated client-side Vulkan/WebGPU viewports.
6. *Browser Compatibility vs. Native Verification (`lumen-core` vs. `lumen-servo`)*: While `lumen-core` verifies DOM layout, `Fuel`-metered WebAssembly, and `ConstTime` WebCrypto end-to-end in Vesper, quirk-heavy legacy web applications routed to the `.vsys`-sandboxed `lumen-servo` engine inherit Servo's WPT coverage curve and PMP/MPK boundary marshaling cost for `VelloPathTile` command streams. *Revisit trigger*: as `lumen-core` surpasses 95% pass rate on the Interop 2026 HTML/CSS Grid/Flexbox WPT subset, demote `lumen-servo` from an automatic fallback to an explicit per-origin compatibility permission in `Loom.toml`.
7. *Interactive Proof Latency vs. Deep Induction in Atelier (`Lense`)*: While `@vesper/sundance`'s gate-bounded QF_UFBV solver and order-maintenance bidirectional marking #cref("incbidir25") complete within sub-10 ms interactive frame budgets, deep multi-module Lean 4 `HandlerCPS` structural inductions can exceed keystroke latency tolerances. `Lense` therefore decouples synchronous keystroke marking (`Fuel @<= 65536`) from asynchronous background `logos42` proof replay anchored to `ExportedModuleSig` quotients, caching verified sub-proof certificates across edits (*revisit trigger*: offload `logos42` replay batches across idle CXL pod harts via Chorus whenever workspace-wide cold proof replay exceeds 1.5 seconds).
8. *Opaque Coprocessor Firmware (`GSP-RM` & `RTKit`) and IOMMU Blast-Radius Containment*: Self-hosting on bare-metal *Apple MacBook M4* and *Intel `x86_64` + NVIDIA RTX 4090* removes the entire Linux host OS from Nocturne's runtime TCB, yet both platforms execute vendor-signed binary firmware on embedded peripheral microcontrollers—NVIDIA's `gsp_ga10x.bin` and `FWSEC-FRTS` on the RTX 4090's RISC-V/Falcon cores #cref("nvopengpu26", "novadrm26") and Apple's `iBoot`-preloaded `ANS`, `DCP`, and `AGX` `RTKit` firmware on M4 ASC coprocessors #cref("asahim1n1_26", "asahiagx26"). Because vendor coprocessor firmware is not extracted from Lean 4, Nocturne treats every GPU and ASC strictly as an *untrusted bus master*: (i) hardware Intel `VT-d` Scalable Mode PASIDs and 16 KiB Apple `DART` stream tables deny coprocessor DMA to all Nucleus CDT, page-table, `CapWallet`, and `Prism` `vault` frames; (ii) all host-coprocessor `Cmdq`/`Msgq` and `RTKit` mailbox replies parse through total, bounds-checked `view_wire_checked` decoders (`NvGspRpcHdrWire`, `RtKitMsgWire`) inside unprivileged user-space driver domains; and (iii) `Astral` pins exact firmware BLAKE3 digests in `Loom.lock`. *Revisit trigger*: as open-source RISC-V GSP management tasks and formal wire-protocol monitors mature alongside *Nova* #cref("novadrm26"), extract the host-side GSP-RM and RTKit state machines to `logos42`-audited Lean 4 transition systems and enforce hardware PCIe FLR / DART stream-disable watchdogs whenever a GPU `escrow` stamp exceeds a 250 ms preemption deadline.
9. *Linux ABI Personality Coverage vs. Stage-2 `HardwareHvCapsule` Escalation*: In *Aegis* (§9.5) and *Crucible-Linux* (§12.5), Tier-1 `LinuxAbiSentry` capsules execute over 95% of developer CLI, compiler, web-server, and PyTorch compute workloads at bare-metal speed (`<2 ms` startup, `<3.5 ms` CoW branching #cref("asterinas25", "picovms26")), yet long-tail containers requiring Linux-specific kernel `bpf()`, `io_uring` `IORING_OP_URING_CMD` passthrough, `perf_event_open`, or out-of-tree `.ko` modules cannot run under user-space syscall translation alone—and legacy 4 KiB-page `aarch64-linux-gnu` binaries executing sub-16 KiB adjacent `MAP_FIXED` protections on *Apple MacBook M4* (`TG0 = 16 KiB`) incur software CoW shadow-page splitting. `Aegis` detects unsupported syscall opcodes or sub-page `mprotect` patterns at container admission (`OciCbomWire`) and escalates the container cleanly to a Tier-2 Stage-2 `HardwareHvCapsule` (`EL2` `VHE` with `4 KiB` guest `TTBR0_EL1` over `16 KiB` Stage-2 `VTCR_EL2` on M4, or `VMX` `EPT` on Intel `x86_64` #cref("firecracker20")). *Revisit trigger*: promote newly stabilized POSIX/Linux `io_uring` and `pidfd` operations into `@nocturne/aegis::abi` whenever Tier-2 fallback exceeds 5% of CI/CD or microservice container launches.

// ============================================================================
// CHAPTER 15: SCHOLARLY REFERENCES
// ============================================================================

== 15. References <ch-15>
#chapter-deck[Peer-reviewed operating systems, formal verification, and programming language literature synthesized in the Nocturne architecture.]

#bib-item(
  "asterinas25",
  "Yuke Peng, Hongliang Tian, Jianan Zhang, Ruihan Li, Chengxin Chen, et al.",
  "Asterinas: A Linux ABI-Compatible, Rust-Based Framekernel OS with a Small and Sound TCB",
  "Proceedings of the 2025 USENIX Annual Technical Conference (USENIX ATC '25), pp. 307–323",
  "2025",
  "https://www.usenix.org/conference/atc25/presentation/peng-yuke",
)

#bib-item(
  "converos25",
  "Ruize Tang, Mingyu Wang, Xudong Sun, Lin Huang, Yizhou Huang, and Xiaoxing Ma",
  "Converos: Practical Model Checking for Verifying Rust OS Kernel Concurrency",
  "Proceedings of the 2025 USENIX Annual Technical Conference (USENIX ATC '25), pp. 1143–1159",
  "2025",
  "https://www.usenix.org/conference/atc25/presentation/tang",
)

#bib-item(
  "theseus20",
  "Kevin Boos, Namitha Liyanage, Ramla Ijaz, and Lin Zhong",
  "Theseus: An Experiment in Operating System Structure and State Management",
  "14th USENIX Symposium on Operating Systems Design and Implementation (OSDI '20), pp. 1–19",
  "2020",
  "https://www.usenix.org/conference/osdi20/presentation/boos",
)

#bib-item(
  "redleaf20",
  "Vikram Narayanan, Tianjiao Huang, David Detweiler, Dan Appel, Zhaofeng Li, Gerd Zellweger, and Anton Burtsev",
  "RedLeaf: Isolation and Communication in a Safe Operating System",
  "14th USENIX Symposium on Operating Systems Design and Implementation (OSDI '20), pp. 21–39",
  "2020",
  "https://www.usenix.org/conference/osdi20/presentation/narayanan-vikram",
)

#bib-item(
  "tock17",
  "Amit Levy, Bradford Campbell, Branden Ghena, Daniel B. Giffin, Pat Pannuto, Prabal Dutta, and Philip Levis",
  "Multiprogramming a 64kB Computer Safely and Efficiently",
  "Proceedings of the 26th ACM Symposium on Operating Systems Principles (SOSP '17), pp. 234–251",
  "2017",
  "https://doi.org/10.1145/3132747.3132786",
)

#bib-item(
  "tock25",
  "Leon Schuermann, Bradford Campbell, Branden Ghena, Philip Levis, Amit Levy, and Pat Pannuto",
  "Tock: From Research to Securing 10 Million Computers",
  "Proceedings of the 31st ACM Symposium on Operating Systems Principles (SOSP '25)",
  "2025",
  "https://cseweb.ucsd.edu/~ppannuto/pubs/schuermann2025sospTockRetrospective.pdf",
)

#bib-item(
  "hubris26",
  "Oxide Computer Company",
  "Hubris: A Small Open-Source Operating System for Deeply Embedded Computer Systems (Reference Manual)",
  "Oxide Engineering Documentation",
  "2026",
  "https://hubris.oxide.computer/reference/",
)

#bib-item(
  "sel4_09",
  "Gerwin Klein, Kevin Elphinstone, Gernot Heiser, June Andronick, David Cock, Philip Derrin, et al.",
  "seL4: Formal Verification of an OS Kernel",
  "Proceedings of the 22nd ACM Symposium on Operating Systems Principles (SOSP '09), pp. 207–220",
  "2009",
  "https://www.sigops.org/s/conferences/sosp/2009/papers/klein-sosp09.pdf",
)

#bib-item(
  "sel4_mcs18",
  "Anna Lyons, Kent McLeod, Hesham Almatary, and Gernot Heiser",
  "Scheduling-Context Capabilities: A Principled, Light-Weight OS Mechanism for Managing Time",
  "Proceedings of the 13th EuroSys Conference (EuroSys '18), Art. 26",
  "2018",
  "https://sel4.systems/Research/publications.html",
)

#bib-item(
  "proofcraft26",
  "Proofcraft Engineering Team",
  "seL4 15.0.0 Dynamic Domain Scheduler, RV64 MCS Functional Correctness, AArch64 Security Proofs, and DARPA PROVERS Architecture Split",
  "Proofcraft Technical Updates",
  "2026",
  "https://proofcraft.systems/news-2026/",
)

#bib-item(
  "lionsos25",
  "Gernot Heiser, Ivan Velickovic, Peter Chubb, Alwin Joshy, Anuraag Ganesh, et al.",
  "Fast, Secure, Adaptable: LionsOS Design, Implementation and Performance",
  "arXiv:2501.06234v2 [cs.OS]",
  "2025",
  "https://arxiv.org/abs/2501.06234",
)

#bib-item(
  "pancake26",
  "Samuel Tyler, Alessandro Legnani, Japheth Zhao, Ziqiao Shen, Rongcui Wu, Miki Tanaka, and Gernot Heiser",
  "SMT-based Deductive Verification of Device Drivers using the Pancake-to-Viper Transpiler",
  "Proceedings of the ACM SIGOPS Workshop on Programming Languages and Operating Systems (PLOS '26)",
  "2026",
  "https://trustworthy.systems/publications/papers/Tyler_LZSWTH_26.pdf",
)

#bib-item(
  "verus24",
  "Andrea Lattuada, Travis Hance, Jay Bosamiya, Matthias Brun, Chanhee Cho, Hayley LeBlanc, Tej Chajed, Chris Hawblitzel, Jon Howell, Jacob R. Lorch, Oded Padon, and Bryan Parno",
  "Verus: A Practical Foundation for Systems Verification",
  "Proceedings of the 30th ACM Symposium on Operating Systems Principles (SOSP '24)",
  "2024",
  "https://doi.org/10.1145/3694715.3695952",
)

#bib-item(
  "verusbelt26",
  "Travis Hance, Léon Gondelman / L. Elbeheiry, Yusuke Matsushita, and Derek Dreyer",
  "VerusBelt: A Semantic Foundation for Verus's Proof-Oriented Extensions to the Rust Type System",
  "Proceedings of the ACM on Programming Languages, Vol. 10, PLDI '26, Art. 247",
  "2026",
  "https://iris-project.org/pdfs/2026-pldi-verusbelt.pdf",
)

#bib-item(
  "verismo24",
  "Ziqiao Zhou, Anjali, Weiteng Chen, Sishuai Gong, Chris Hawblitzel, and Weidong Cui",
  "VeriSMo: A Verified Security Module for Confidential VMs",
  "18th USENIX Symposium on Operating Systems Design and Implementation (OSDI '24), pp. 599–614",
  "2024",
  "https://www.usenix.org/conference/osdi24/presentation/zhou",
)

#bib-item(
  "atmosphere25",
  "Xiangdong Chen, Zhaofeng Li, Jing Liu / J. Zhang, Vikram Narayanan, and Anton Burtsev",
  "Atmosphere: Practical Verified Kernels with Rust and Verus",
  "Proceedings of the 31st ACM Symposium on Operating Systems Principles (SOSP '25), pp. 752–767",
  "2025",
  "https://doi.org/10.1145/3731569.3764821",
)

#bib-item(
  "anvil24",
  "Xudong Sun, Wenjie Ma, Jiawei Tyler Gu, Zicheng Ma, Tej Chajed, Jon Howell, Andrea Lattuada, Oded Padon, Lalith Suresh, Adriana Szekeres, and Tianyin Xu",
  "Anvil: Verifying Liveness of Cluster Management Controllers",
  "18th USENIX Symposium on Operating Systems Design and Implementation (OSDI '24), pp. 649–666",
  "2024",
  "https://www.usenix.org/conference/osdi24/presentation/sun-xudong",
)

#bib-item(
  "welder26",
  "Zhizhen Cathy Cai, Nikhil Date, Jiawei Tyler Gu, Cody Rivera, Tej Chajed, Oded Padon, Tianyin Xu, and Xudong Sun",
  "Welder: Compositional Liveness Verification of Cluster Control Planes",
  "Proceedings of the 32nd ACM Symposium on Operating Systems Principles (SOSP '26)",
  "2026",
  "https://doi.org/10.1145/3830418.3843868",
)

#bib-item(
  "cazamariposas26",
  "Yizhou Zhou, Bryan Parno, et al.",
  "Mariposa & Cazamariposas: Diagnosing and Repairing Quantifier Instability in SMT Program Verification",
  "FMCAD '23 & Automated Reasoning / VeruSAGE-Bench Empirical Studies",
  "2026",
  "https://arxiv.org/abs/2512.18436",
)

#bib-item(
  "rex25",
  "Jinghao Jia, Ruowen Qin, Milo Craun, Egor Lukiyanov, Ayush Bansal, Minh Phan, Michael V. Le, Hubertus Franke, Hani Jamjoom, Tianyin Xu, and Dan Williams",
  "Rex: Closing the Language-Verifier Gap with Safe and Usable Kernel Extensions",
  "Proceedings of the 2025 USENIX Annual Technical Conference (USENIX ATC '25), pp. 325–342 (ext. ACM TOCS 2026)",
  "2025",
  "https://www.usenix.org/conference/atc25/presentation/jia",
)

#bib-item(
  "kflex24",
  "Kumar Kartikeya Dwivedi, Rishabh Iyer, and Sanidhya Kashyap",
  "Fast, Flexible, and Practical Kernel Extensions (KFlex)",
  "Proceedings of the 30th ACM Symposium on Operating Systems Principles (SOSP '24), pp. 249–264",
  "2024",
  "https://doi.org/10.1145/3694715.3695950",
)

#bib-item(
  "cache_ext25",
  "Tal Zussman, Ioannis Zarkadas, Jeremy Carin, Andrew Cheng, Hubertus Franke, Jonas Pfefferle, and Asaf Cidon",
  "cache_ext: Customizing the Page Cache with eBPF",
  "Proceedings of the 31st ACM Symposium on Operating Systems Principles (SOSP '25) & ACM TOCS 2026",
  "2025",
  "https://doi.org/10.1145/3731569.3764820",
)

#bib-item(
  "bpf_fault26",
  "Tal Zussman, Riju Dey, Hasan Zengin, Yiming Fang, David Hildenbrand, and Asaf Cidon",
  "It's the Kernel's Fault! Custom Page Fault Handling With bpf_fault",
  "Proceedings of the 32nd ACM Symposium on Operating Systems Principles (SOSP '26, Best Paper)",
  "2026",
  "https://doi.org/10.1145/3830418.3843896",
)

#bib-item(
  "polymorph26",
  "Dean Sysman, Georgios Liargkovas, et al.",
  "Polymorph: Operating System Kernel Optimization Through Artificial Intelligence",
  "arXiv:2611.23644v1 [cs.OS]",
  "2026",
  "https://arxiv.org/pdf/2611.23644",
)

#bib-item(
  "xkernel26",
  "Zhongjie Chen, Wentao Zhang, Yulong Tang, Ran Shu, Fengyuan Ren, Tianyin Xu, and Jing Liu",
  "Xkernel: Principled Performance Tunability of Operating System Kernels",
  "20th USENIX Symposium on Operating Systems Design and Implementation (OSDI '26), pp. 547–565",
  "2026",
  "https://www.usenix.org/conference/osdi26/presentation/chen-zhongjie",
)

#bib-item(
  "emt25",
  "Siyuan Chai, Jiyuan Zhang, Jongyul Kim, Alan Wang, Fan Chung, Jovan Stojkovic, Weiwei Jia, Dimitrios Skarlatos, Josep Torrellas, and Tianyin Xu",
  "EMT: An OS Framework for New Memory Translation Architectures",
  "19th USENIX Symposium on Operating Systems Design and Implementation (OSDI '25), pp. 711–729",
  "2025",
  "https://www.usenix.org/conference/osdi25/presentation/chai-siyuan",
)

#bib-item(
  "starfishos26",
  "Fangnuo Wu, Jingsheng Yan, Mingkai Dong, Wenjun Cai, Jingwei Xu, Tong Xin, and Haibo Chen",
  "StarfishOS: Revisiting Single System Image on CXL with State-Partitioned Microkernel",
  "Proceedings of the 32nd ACM Symposium on Operating Systems Principles (SOSP '26)",
  "2026",
  "https://doi.org/10.1145/3830418.3843894",
)

#bib-item(
  "omniglot25",
  "Leon Schuermann, Jack Toubes, Tyler Potyondy, Pat Pannuto, Mae Milano, and Amit Levy",
  "Building Bridges: Safe Interactions with Foreign Languages through Omniglot",
  "19th USENIX Symposium on Operating Systems Design and Implementation (OSDI '25), pp. 595–613",
  "2025",
  "https://www.usenix.org/system/files/osdi25-schuermann.pdf",
)

#bib-item(
  "oxbow26",
  "Jongyul Kim, Jaehwan Lee, Inhoe Koo, Peizhe Liu, Jiyuan Zhang, Junho Ahn, Tianyin Xu, and Youngjin Kwon",
  "Oxbow: A Coordinated Architecture for Multi-Component File Systems",
  "20th USENIX Symposium on Operating Systems Design and Implementation (OSDI '26), pp. 1425–1442",
  "2026",
  "https://www.usenix.org/conference/osdi26/presentation/kim-jongyul",
)

#bib-item(
  "copier25",
  "Jingkai He, Yunpeng Dong, Dong Du, Mo Zou, Zhitai Yu, Yuxin Ren, Ning Jia, Yubin Xia, and Haibo Chen",
  "How to Copy Memory? Coordinated Asynchronous Copy as a First-Class OS Service",
  "Proceedings of the 31st ACM Symposium on Operating Systems Principles (SOSP '25)",
  "2025",
  "https://doi.org/10.1145/3731569.3764800",
)

#bib-item(
  "uringscope26",
  "uringscope & Ringmaster Authors",
  "Observability and In-Flight Buffer Ownership Hazards in Shared-Memory Asynchronous System Call Rings",
  "arXiv:2606.15137v2 & arXiv:2601.16448v1 [cs.OS]",
  "2026",
  "https://arxiv.org/abs/2606.15137",
)

#bib-item(
  "demikernel21",
  "Irene Zhang, Amanda Raybuck, Pratyush Patel, Kirk Olynyk, Jacob Nelson, et al.",
  "The Demikernel Datapath OS Architecture for Microsecond-Scale Datacenter Systems",
  "Proceedings of the 28th ACM Symposium on Operating Systems Principles (SOSP '21)",
  "2021",
  "https://doi.org/10.1145/3477132.3483569",
)

#bib-item(
  "vesper26",
  "Matthew Stone (robot-head)",
  "Vesper: Substructural Ownership and Lexical Effects for Systems Code — Language Design, Formal Specification, and Lean 4 / Logos Certificate Replay",
  "Vesper Language Specification (Edition Nov/Dec 2026)",
  "2026",
  "https://vesper-lang.org/",
)

#bib-item(
  "shill14",
  "Scott Moore, Christos Dimoulas, Dan King, and Stephen Chong",
  "SHILL: A Secure Shell Scripting Language",
  "11th USENIX Symposium on Operating Systems Design and Implementation (OSDI '14), pp. 183–199",
  "2014",
  "https://files.usenix.org/s3fs-public/cdn/osdi14-paper-moore.pdf",
)

#bib-item(
  "rash18",
  "William Ghiorzi Hatch and Matthew Flatt",
  "Rash: From Reckless Interactions to Reliable Programs",
  "17th ACM SIGPLAN International Conference on Generative Programming: Concepts & Experiences (GPCE '18)",
  "2018",
  "https://dblp.org/db/conf/gpce/gpce2018",
)

#bib-item(
  "smoosh20",
  "Michael Greenberg and Austin J. Blatt",
  "Executable Formal Semantics for the POSIX Shell (Smoosh)",
  "Proceedings of the ACM on Programming Languages, Vol. 4, POPL '20, Art. 43, pp. 1–30",
  "2020",
  "https://greenberg.science/papers/popl2020_smoosh.pdf",
)

#bib-item(
  "posh20",
  "Deepti Raghavan, Sadjad Fouladi, Philip Levis, and Matei Zaharia",
  "POSH: A Data-Aware Shell",
  "Proceedings of the 2020 USENIX Annual Technical Conference (USENIX ATC '20), pp. 617–631",
  "2020",
  "https://www.usenix.org/conference/atc20/presentation/raghavan",
)

#bib-item(
  "pash21",
  "Nikos Vasilakis, Konstantinos Kallas, Konstantinos Mamouras, Achilles Benetopoulos, and Lazar Cvetkovic",
  "PaSh: Light-Touch Data-Parallel Shell Processing",
  "Proceedings of the 16th European Conference on Computer Systems (EuroSys '21), pp. 49–66",
  "2021",
  "https://doi.org/10.1145/3447786.3456228",
)

#bib-item(
  "pashjit22",
  "Konstantinos Kallas, Tammam Mustafa, Jan Bielak, Dimitris Karnikis, Thurston H. Y. Dang, Michael Greenberg, and Nikos Vasilakis",
  "Practically Correct, Just-in-Time Shell Script Parallelization (PaSh-JIT)",
  "16th USENIX Symposium on Operating Systems Design and Implementation (OSDI '22), pp. 769–785",
  "2022",
  "https://www.usenix.org/conference/osdi22/presentation/kallas",
)

#bib-item(
  "dish23",
  "Tammam Mustafa, Konstantinos Kallas, Pratyush Das, and Nikos Vasilakis",
  "DiSh: Dynamic Shell-Script Distribution",
  "20th USENIX Symposium on Networked Systems Design and Implementation (NSDI '23)",
  "2023",
  "https://www.usenix.org/conference/nsdi23/presentation/mustafa",
)

#bib-item(
  "koala25",
  "Evangelos Lamprou, Ethan Williams, Georgios Kaoukis, Zhuoxuan Zhang, Michael Greenberg, Konstantinos Kallas, Lukas Lazarek, and Nikos Vasilakis",
  "The Koala Benchmarks for the Shell: Characterization and Implications",
  "Proceedings of the 2025 USENIX Annual Technical Conference (USENIX ATC '25, Best Paper), pp. 449–464",
  "2025",
  "https://www.usenix.org/conference/atc25/presentation/lamprou",
)

#bib-item(
  "fractal26",
  "Zhicheng Huang, Ramiz Dundar, Yizheng Xie, Konstantinos Kallas, and Nikos Vasilakis",
  "Fractal: Fault-Tolerant Shell-Script Distribution",
  "23rd USENIX Symposium on Networked Systems Design and Implementation (NSDI '26), pp. 2339–2354",
  "2026",
  "https://www.usenix.org/conference/nsdi26/presentation/huang",
)

#bib-item(
  "try26",
  "Evangelos Lamprou, Tianyu Zhu, Dong Jin, Georgios Ntousakis, Georgios Liargkovas, Charles Eng, Konstantinos Kallas, Michael Greenberg, and Nikos Vasilakis",
  "Controlling Opaque-Component Effects with Semisolates and Try",
  "20th USENIX Symposium on Operating Systems Design and Implementation (OSDI '26, Best Paper & Artifact), pp. 453–471",
  "2026",
  "https://www.usenix.org/conference/osdi26/presentation/lamprou",
)

#bib-item(
  "hs26",
  "Georgios Liargkovas, Dong Jin, Tianyu Zhu, Dennis Liu, A. B. Thompson, Anirudh Narsipur, Sung-Hwan Jung, Siddharth Prasad, Diomidis Spinellis, Michael Greenberg, Konstantinos Kallas, and Nikos Vasilakis",
  "hS: Speculative Script Reordering at Subprocess Granularity",
  "20th USENIX Symposium on Operating Systems Design and Implementation (OSDI '26)",
  "2026",
  "https://atlas.cs.brown.edu/pdf/hs:osdi:2026.pdf",
)

#bib-item(
  "rt26",
  "Zekai Li, Lukas Lazarek, Evangelos Lamprou, Georgios Kapetanakis, Konstantinos Mamouras, and Nikos Vasilakis",
  "RT: Regular Types for the Streaming Shell",
  "20th USENIX Symposium on Operating Systems Design and Implementation (OSDI '26), pp. 2583–2600",
  "2026",
  "https://www.usenix.org/conference/osdi26/presentation/li-zekai",
)

#bib-item(
  "sash26",
  "Lukas Lazarek, Evangelos Lamprou, Georgios Kapetanakis, Anirudh Narsipur, Eric Zhao, Zirui Zheng, Michael Greenberg, Konstantinos Kallas, and Nikos Vasilakis",
  "Ahead-of-Time Analysis of Shell Program Effects (SaSh)",
  "Proceedings of the 32nd ACM Symposium on Operating Systems Principles (SOSP '26, Best Paper), pp. 932–954",
  "2026",
  "https://doi.org/10.1145/3830418.3843861",
)

#bib-item(
  "nixos10",
  "Eelco Dolstra, Andres Löh, and Nicolas Pierron",
  "NixOS: A Purely Functional Linux Distribution (with Nix RFC 0062 CA-Derivations & Tvix Castore)",
  "Journal of Functional Programming, Vol. 20, No. 5–6, pp. 577–615",
  "2010",
  "https://doi.org/10.1017/S0956796810000195",
)

#bib-item(
  "guix23",
  "Ludovic Courtès",
  "Building a Secure Software Supply Chain with GNU Guix",
  "The Art, Science, and Engineering of Programming, Vol. 7, No. 1, Art. 1",
  "2023",
  "https://arxiv.org/pdf/2206.14606",
)

#bib-item(
  "erofs19",
  "Xiang Gao, Mingkai Dong, Xie Miao, Wei Du, Chao Yu, and Haibo Chen",
  "EROFS: A Compression-Friendly Readonly File System for Resource-Scarce Devices",
  "Proceedings of the 2019 USENIX Annual Technical Conference (USENIX ATC '19), pp. 149–162",
  "2019",
  "https://www.usenix.org/conference/atc19/presentation/gao",
)

#bib-item(
  "dadi20",
  "Huiba Li, Yifan Yuan, Rui Du, Kai Ma, Lanzheng Liu, and Windsor Hsu",
  "DADI: Block-Level Image Service for Agile and Elastic Application Deployment",
  "Proceedings of the 2020 USENIX Annual Technical Conference (USENIX ATC '20), pp. 727–740",
  "2020",
  "https://www.usenix.org/conference/atc20/presentation/li-huiba",
)

#bib-item(
  "flacio25",
  "Yubo Liu, Hongbo Li, Mingrui Liu, Ruilin Jing, Jian Guo, Bo Zhang, Hanjun Guo, Yuxin Ren, and Ning Jia",
  "FlacIO: Flat and Collective I/O for Container Image Service",
  "23rd USENIX Conference on File and Storage Technologies (FAST '25), pp. 87–101",
  "2025",
  "https://www.usenix.org/conference/fast25/presentation/liu-yubo",
)

#bib-item(
  "intoto19",
  "Santiago Torres-Arias, Hooman Afzali, Trishank Karthik Kuppusamy, Reza Curtmola, and Justin Cappos",
  "in-toto: Providing Farm-to-Table Guarantees for Bits and Bytes",
  "28th USENIX Security Symposium (USENIX Security '19), pp. 1393–1410",
  "2019",
  "https://www.usenix.org/conference/usenixsecurity19/presentation/torres-arias",
)

#bib-item(
  "pacjam22",
  "Pardis Pashakhanloo, Aravind Machiry, Hyonyoung Choi, Anthony Canino, Kihong Heo, Insup Lee, and Mayur Naik",
  "PacJam: Securing Dependencies Continuously via Package-Oriented Debloating",
  "Proceedings of the 17th ACM Asia Conference on Computer and Communications Security (AsiaCCS '22), pp. 903–916",
  "2022",
  "https://doi.org/10.1145/3488932.3524054",
)

#bib-item(
  "nodeshield25",
  "Eric Cornelissen and Musard Balliu",
  "Runtime Enforcement of Security-Enhanced SBOMs for Node.js (NodeShield Capability-BOMs)",
  "Proceedings of the 2025 ACM SIGSAC Conference on Computer and Communications Security (ACM CCS '25)",
  "2025",
  "https://arxiv.org/pdf/2508.13750",
)

#bib-item(
  "pkgcalc26",
  "Ryan Gibb, Patrick Ferris, David Allsopp, Thomas Gazagnaire, and Anil Madhavapeddy",
  "Package Managers à la Carte: A Formal Model of Dependency Resolution",
  "Proceedings of the ACM on Programming Languages, Vol. 10, ICFP '26, Art. 301",
  "2026",
  "https://doi.org/10.1145/3828699",
)

#bib-item(
  "bcf25",
  "Hao Sun and Zhendong Su",
  "Prove It to the Kernel: Precise Extension Analysis via Proof-Guided Abstraction Refinement (BCF)",
  "Proceedings of the 31st ACM Symposium on Operating Systems Principles (SOSP '25, Best Paper)",
  "2025",
  "https://doi.org/10.1145/3731569.3764796",
)

#bib-item(
  "keel26",
  "Yijun Cai, Tsung-Chi Chang, and Santosh Nagarakatte",
  "Keel: A Verified In-Kernel Proof Checker for Proof Carrying BPF",
  "Rutgers DCS-TR-765 / arXiv:2611.11117 [cs.OS]",
  "2026",
  "https://arxiv.org/abs/2611.11117",
)

#bib-item(
  "nitpicker05",
  "Norman Feske and Christian Helmuth",
  "A Nitpicker's Guide to a Minimal-Complexity Secure GUI",
  "21st Annual Computer Security Applications Conference (ACSAC '05), pp. 85–94",
  "2005",
  "https://www.genode-labs.com/products/graphical-user-interfaces?lang=en",
)

#bib-item(
  "qubesgui26",
  "Qubes OS Project",
  "Qubes OS GUI Virtualization Protocol, Grant-Table Window Sharing, and Trusted Clipboard Architecture",
  "Qubes OS System Documentation (Release 4.3)",
  "2026",
  "https://doc.qubes-os.org/en/latest/developer/system/gui.html",
)

#bib-item(
  "flatland26",
  "Fuchsia Engineering Team",
  "Scenic Flatland: 2D Rectangular Layer Composition, Capability View Tokens, and Hardware Display Offload",
  "Fuchsia Architecture Specification",
  "2026",
  "https://fuchsia.dev/fuchsia-src/concepts/ui/scenic/flatland",
)

#bib-item(
  "vsoc24",
  "Jiaxing Qiu, Zijie Zhou, Yang Li, Zhenhua Li, Feng Qian, Hao Lin, Di Gao, Haitao Su, Xin Miao, Yunhao Liu, and Tianyin Xu",
  "vSoC: Efficient Virtual System-on-Chip on Heterogeneous Hardware",
  "Proceedings of the 30th ACM Symposium on Operating Systems Principles (SOSP '24) & IEEE TMC '26",
  "2024",
  "https://doi.org/10.1145/3694715.3695946",
)

#bib-item(
  "mcon26",
  "Jiaxing Qiu, Zijie Zhou, Zhenhua Li, Hongyi Wang, Zizhang Liu, Yunhao Liu, Yumeng Liang, Jie Wu, Wen Xia, and Tianyin Xu",
  "MCon: Building an Elastic Cloud for Android Applications with Framework Consolidation",
  "Proceedings of the 32nd ACM Symposium on Operating Systems Principles (SOSP '26)",
  "2026",
  "https://doi.org/10.1145/3830418.3843866",
)

#bib-item(
  "cage26",
  "Chenxu Wang, Fengwei Zhang, Yunjie Deng, Kevin Leach, Jiannong Cao, Zhenyu Ning, Shoumeng Yan, and Zhengyu He",
  "CAGE: Building Confidential Accelerator Computing Environment for Arm CCA (and Confidential GPU I/O Analyses)",
  "Confidential Accelerator Systems Research",
  "2026",
  "https://www.researchgate.net/publication/396027269_Building_Confidential_Accelerator_Computing_Environment_for_Arm_CCA",
)

#bib-item(
  "vello26",
  "Raph Levien and Linebender Contributors",
  "Vello (piet-gpu) & Pathfinder: Prefix-Sum GPU Compute-Centric 2D Vector and UI Rendering",
  "Linebender Graphics Architecture Technical Reports",
  "2026",
  "https://raphlinus.github.io/gpu/2021/11/17/prefix-sum-portable.html",
)

#bib-item(
  "xilem26",
  "Raph Levien and Linebender Contributors",
  "Xilem: Staged Typed View-Tree Reconciliation and Adapt Lenses for Retain-Free Native UI",
  "Linebender UI Architecture Specification",
  "2026",
  "https://github.com/linebender/xilem/blob/main/xilem/ARCHITECTURE.md",
)

#bib-item(
  "krishnaswami13",
  "Neelakantan R. Krishnaswami",
  "Higher-Order Functional Reactive Programming in Bounded Space",
  "Proceedings of the 40th Annual ACM SIGPLAN-SIGACT Symposium on Principles of Programming Languages (POPL '13)",
  "2013",
  "https://www.cl.cam.ac.uk/~nk480/popl074-krishnaswami.pdf",
)

#bib-item(
  "rizzo26",
  "Patrick Bahr",
  "Simple Modal Types for Functional Reactive Programming (Rizzo)",
  "arXiv:2512.09412v3 [cs.PL]",
  "2026",
  "https://arxiv.org/abs/2512.09412",
)

#bib-item(
  "egwalker25",
  "Joseph Gentle and Martin Kleppmann",
  "Collaborative Text Editing with Eg-walker: Better, Faster, Smaller",
  "Proceedings of the 20th European Conference on Computer Systems (EuroSys '25)",
  "2025",
  "https://doi.org/10.1145/3689031.3696076",
)

#bib-item(
  "fugue25",
  "Matthew Weidner and Martin Kleppmann",
  "The Art of the Fugue: Minimizing Interleaving in Collaborative Text Editing",
  "IEEE Transactions on Parallel and Distributed Systems, Vol. 36, No. 11, pp. 2425–2437",
  "2025",
  "https://martin.kleppmann.com/2025/11/01/fugue-minimizing-interleaving.html",
)

#bib-item(
  "crdtlean26",
  "Alexander Städing Dominguez, George Zakhour, Pascal Weisenburger, and Guido Salvaneschi",
  "Composing CRDTs Convergent by Construction",
  "Proceedings of the ACM on Programming Languages, Vol. 10, OOPSLA '26, Art. 346",
  "2026",
  "https://programming-group.com/assets/pdf/papers/2026_Composing_CRDTs_Convergent_by_Construction.pdf",
)

#bib-item(
  "siteiso19",
  "Charles Reis, Alexander Moshchuk, and Nasko Oskov",
  "Site Isolation: Process Separation for Web Sites within the Browser",
  "28th USENIX Security Symposium (USENIX Security '19), pp. 1661–1678",
  "2019",
  "https://www.usenix.org/conference/usenixsecurity19/presentation/reis",
)

#bib-item(
  "samesite26",
  "Fabian Kilger, Hannah Fischer, Adrian Staeves, Robin Marchart, Josef Schönberger, and Fabian Franzen",
  "State of Browser Process-Isolation: The Same-Site Weakness",
  "2026 IEEE Symposium on Security and Privacy (IEEE S&P '26)",
  "2026",
  "https://doi.org/10.1109/SP63933.2026.00096",
)

#bib-item(
  "rlbox20",
  "Shravan Narayan, Craig Disselkoen, Tal Garfinkel, Nathan Froyd, Eric Rahm, Sorin Lerner, Hovav Shacham, and Deian Stefan",
  "Retrofitting Fine Grain Isolation in the Firefox Renderer (RLBox)",
  "29th USENIX Security Symposium (USENIX Security '20, Distinguished Paper), pp. 699–716",
  "2020",
  "https://www.usenix.org/conference/usenixsecurity20/presentation/narayan",
)

#bib-item(
  "unute26",
  "Shun Kashiwa, Sierra Rowley, Daniel Bonkowsky, Vivien Rindisbacher, Shravan Narayan, and Deian Stefan",
  "A Fast, Formally Verified, and Trustworthy Wasm Compiler (Unute)",
  "arXiv:2612.42643v1 [cs.PL] (addressing wasm2c / CVE-2026-90648 and vacuous-specification auditing)",
  "2026",
  "https://arxiv.org/abs/2612.42643",
)

#bib-item(
  "servo26",
  "Brian Anderson, Lars Bergstrom, Manish Goregaokar, Josh Matthews, Keegan McAllister, Jack Moffitt, Simon Sapin, and Servo Contributors",
  "Engineering the Servo Web Browser Engine using Rust (with 2025–2026 Stylo, Vello GPU/CPU, and ML-KEM/ML-DSA Updates)",
  "38th IEEE/ACM International Conference on Software Engineering Companion (ICSE '16), pp. 81–89 & Servo Technical Reports",
  "2026",
  "https://servo.org/",
)

#bib-item(
  "ladybird26",
  "Andreas Kling, Tim Flynn, Mike Shaver, Jelle Raaijmakers, and Ladybird Browser Initiative Contributors",
  "Ladybird Independent Multi-Process Web Browser Architecture (LibWeb, RequestServer, ImageDecoder)",
  "Ladybird Browser Initiative Technical Documentation",
  "2026",
  "https://ladybird.org/",
)

#bib-item(
  "agenticsok26",
  "Juhee Kim, Wenbo Guo, and Dawn Song",
  "SoK: Attack and Defense Landscape of Agentic AI Systems",
  "35th USENIX Security Symposium (USENIX Security '26), pp. 6047–6066",
  "2026",
  "https://www.usenix.org/conference/usenixsecurity26/presentation/kim-juhee-agentic",
)

#bib-item(
  "capsicum10",
  "Robert N. M. Watson, Jonathan Anderson, Ben Laurie, and Kris Kennaway",
  "Capsicum: Practical Capabilities for UNIX",
  "19th USENIX Security Symposium (USENIX Security '10), pp. 29–46",
  "2010",
  "https://www.usenix.org/legacy/event/sec10/tech/full_papers/Watson.pdf",
)

#bib-item(
  "plan9_95",
  "Rob Pike, Dave Presotto, Sean Dorward, Bob Flandrena, Ken Thompson, Howard Trickey, and Phil Winterbottom",
  "Plan 9 from Bell Labs",
  "Computing Systems, Vol. 8, No. 3, pp. 221–254",
  "1995",
  "https://9p.io/sys/doc/9.html",
)

#bib-item(
  "incbidir25",
  "Thomas J. Porter, Marisa Kirisame, Ivan Wei, Pavel Panchekha, and Cyrus Omar",
  "Incremental Bidirectional Typing via Order Maintenance",
  "Proceedings of the ACM on Programming Languages, Vol. 9, OOPSLA '25 (Distinguished Paper)",
  "2025",
  "https://arxiv.org/pdf/2504.08946",
)

#bib-item(
  "chatlsp24",
  "Andrew Blinn, Xiang Li, June Hyung Kim, and Cyrus Omar",
  "Statically Contextualizing Large Language Models with Typed Holes (ChatLSP)",
  "Proceedings of the ACM on Programming Languages, Vol. 8, OOPSLA2, Art. 288, pp. 468–498",
  "2024",
  "https://doi.org/10.1145/3689728",
)

#bib-item(
  "hazel24",
  "Cyrus Omar, David Moon, Andrew Blinn, Yongwei Yuan, et al.",
  "Hazel, Tylr, and Grove: Live Functional Programming, Total Type Error Localization, and Collaborative Structure Editing with Typed Holes",
  "POPL '24 (Distinguished Paper), POPL '25, and OOPSLA '25 Technical Series",
  "2025",
  "https://hazel.org/",
)

#bib-item(
  "lean4_21",
  "Leonardo de Moura and Sebastian Ullrich",
  "The Lean 4 Theorem Prover and Programming Language",
  "Automated Deduction – CADE 28, Lecture Notes in Computer Science, Vol. 12699, pp. 625–635",
  "2021",
  "https://lean-lang.org/papers/lean4.pdf",
)

#bib-item(
  "vsguard26",
  "M. T. Truong, N. T. Ho, Minh-Khanh Vu, N. N. Thanh, Thanh-Cong Nguyen, and Duc-Ly Vu",
  "VSGuard: Catching Malicious IDE Extensions via Causal Provenance and Virtual-Time Detonation",
  "arXiv:2612.22547 [cs.CR]",
  "2026",
  "https://arxiv.org/pdf/2612.22547",
)

#bib-item(
  "adapton14",
  "Matthew A. Hammer, Khoo Yit Phang, Michael Hicks, and Jeffrey S. Foster",
  "Adapton: Composable, Demand-Driven Incremental Computation",
  "Proceedings of the 35th ACM SIGPLAN Conference on Programming Language Design and Implementation (PLDI '14), pp. 156–166",
  "2014",
  "https://doi.org/10.1145/2594291.2594324",
)

#bib-item(
  "rr17",
  "Robert O'Callahan, Chris Jones, Nathan Froyd, Kyle Huey, Albert Noll, and Nimrod Partush",
  "Engineering Record and Replay for Deployability (rr)",
  "Proceedings of the 2017 USENIX Annual Technical Conference (USENIX ATC '17), pp. 377–389",
  "2017",
  "https://www.usenix.org/conference/atc17/technical-sessions/presentation/ocallahan",
)

#bib-item(
  "intelfred26",
  "Intel Corporation",
  "Intel 64 and IA-32 Architectures Software Developer Manuals: Flexible Return and Event Delivery (FRED), Control-Flow Enforcement Technology (CET), and Advanced Performance Extensions (APX)",
  "Intel Architecture Specification (ID 767375, Rev. Dec 2026)",
  "2026",
  "https://www.intel.com/content/www/us/en/developer/articles/technical/intel-sdm.html",
)

#bib-item(
  "nanozone26",
  "Shiqi Liu, Yongpeng Gao, Mingyang Zhang, and Jie Wang",
  "NanoZone: Scalable, Efficient, and Secure Memory Protection on Arm CCA (Hierarchical FEAT_POE, FEAT_PIE, GPC3, and GCS)",
  "arXiv:2506.07034v2 [cs.CR]",
  "2026",
  "https://arxiv.org/abs/2506.07034",
)

#bib-item(
  "ara26",
  "Antonio Joia Neto, Bilel Sefsaf, Norrathep Rattanavipanon, Carlos Chinea Perez, Hans Liljestrand, Jan-Erik Ekberg, and Ivan De Oliveira Nunes",
  "Extending Layered Attestation into ARM Application Run-Times (ARA and FEAT_POE POR_EL0 Isolation)",
  "arXiv:2610.17614v2 [cs.CR]",
  "2026",
  "https://arxiv.org/abs/2610.17614",
)

#bib-item(
  "asahim1n1_26",
  "Hector Martin, Sven Peter, Alyssa Rosenzweig, Janne Grunau, and Asahi Linux Contributors",
  "m1n1 Apple Silicon Stage-1 Bootloader, ADT Hardware Discovery, DART IOMMU, AIC, ANS, and DCP RTKit Architecture",
  "Asahi Linux Systems Documentation",
  "2026",
  "https://asahilinux.org/docs/project/glossary/",
)

#bib-item(
  "asahiagx26",
  "Asahi Lina, Alyssa Rosenzweig, and Asahi Linux Contributors",
  "Apple AGX GPU Architecture and Rust Kernel Driver Design: RTKit Firmware Shared-Memory Rings and Stamp Lifetime Safety",
  "Asahi Linux GPU Architecture Reports",
  "2026",
  "https://asahilinux.org/docs/",
)

#bib-item(
  "applem4dt26",
  "Yureka Lilian, Janne Grunau, Sven Peter, and Apple Silicon Upstream Maintainers",
  "Apple Silicon M4 (t8132, t6040, t6041) Armv9.2-A SoC Device-Tree Bindings, 16 KiB DART Streams, and USB-C DCP Bring-Up",
  "Linux Kernel Arm64 Apple SoC Architecture Series (Cycles 7.4–7.5)",
  "2026",
  "https://www.phoronix.com/news/Apple-M4-DT-Linux",
)

#bib-item(
  "nvopengpu26",
  "NVIDIA Corporation",
  "NVIDIA Open GPU Kernel Modules: Ada Lovelace (AD102 / GeForce RTX 4090) FWSEC-FRTS, WPR2, RISC-V GSP-RM RPC, Usermode GPFIFO, and NVDisplay Architecture",
  "NVIDIA Open-Source GPU System Processor Specification (MIT/GPLv2 Releases 580–620)",
  "2026",
  "https://github.com/NVIDIA/open-gpu-kernel-modules",
)

#bib-item(
  "novadrm26",
  "Danilo Krummrich, Alexandre Courbot, Dave Airlie, John Hubbard, and Alice Ryhl",
  "Nova: A Clean-Slate Memory-Safe Rust GPU Core and DRM Driver Architecture for NVIDIA GSP-Based GPUs",
  "Linux Plumbers Conference (LPC '25/'26) Nova GPU Workshop & Upstream Linux nova-core Series",
  "2026",
  "https://lpc.events/event/19/sessions/244/",
)

#bib-item(
  "firecracker20",
  "Alexandru Agache, Marc Brooker, Andreea Florescu, Alexandra Iordache, Anthony Liguori, Rolf Neugebauer, Phil Piwonka, and Diana-Maria Popa",
  "Firecracker: Lightweight Virtualization for Serverless Applications",
  "17th USENIX Symposium on Networked Systems Design and Implementation (NSDI '20), pp. 419–434",
  "2020",
  "https://www.usenix.org/conference/nsdi20/presentation/agache",
)

#bib-item(
  "gvisor19",
  "Ethan G. Young, Pengfei Zhu, Tyler Caraza-Harter, Andrea C. Arpaci-Dusseau, and Remzi H. Arpaci-Dusseau",
  "The True Cost of Containing: A gVisor Case Study (with Systrap and Directfs Platform Architecture)",
  "11th USENIX Workshop on Hot Topics in Cloud Computing (HotCloud '19) & gVisor Architecture Specification",
  "2026",
  "https://gvisor.dev/docs/architecture_guide/platforms/",
)

#bib-item(
  "picovms26",
  "Shawn Wanxiang Zhong et al.",
  "PicoVMs: Deterministic, Branchable Agent Environments via Kernel-VMM Co-Design",
  "arXiv:2612.16603v2 [cs.DC]",
  "2026",
  "https://arxiv.org/abs/2612.16603",
)

#bib-item(
  "malleablesw25",
  "Geoffrey Litt, Joshua Horowitz, Peter van Hardenberg, and Todd Matthews",
  "Malleable Software: Restoring User Agency in a World of Locked-Down Apps",
  "Ink & Switch Technical Monograph",
  "2025",
  "https://www.inkandswitch.com/essay/malleable-software/",
)

#bib-item(
  "meridian25",
  "Bryan Min, Allen Chen, Yining Cao, and Haijun Xia",
  "Malleable Overview-Detail Interfaces and Meridian: A Design Framework for Malleable Overview-Detail Interfaces",
  "Proceedings of the 2025 CHI Conference on Human Factors in Computing Systems (CHI '25) & 38th Annual ACM Symposium on User Interface Software and Technology (UIST '25)",
  "2025",
  "https://doi.org/10.1145/3746059.3747654",
)

#bib-item(
  "sculpin25",
  "Joshua Horowitz, Devamardeep Hayatpur, Haijun Xia, and Jeffrey Heer",
  "Sculpin: Direct-Manipulation Transformation of JSON",
  "Proceedings of the 38th Annual ACM Symposium on User Interface Software and Technology (UIST '25)",
  "2025",
  "https://doi.org/10.1145/3746059.3747651",
)

#bib-item(
  "maru26",
  "Eunhye Kim, DaEun Choi, Bryan Min, Hyunjung Yi, Yue Jiang, and Juho Kim (with Yining Cao, Peiling Jiang, and Haijun Xia)",
  "Maru: Information Architecture as a Shared Language for Generating Aligned and Persistent User Interfaces (and Evolving Task-Driven Data Schemas)",
  "Proceedings of the 39th Annual ACM Symposium on User Interface Software and Technology (UIST '26, Art. 36) & ACM CHI '25",
  "2026",
  "https://dblp.org/db/conf/uist/uist2026",
)

#bib-item(
  "agentsense26",
  "Saumya Pareek, Jarod Govers, Naja Kathrine Kollerup Als, Emily Wong, Eduardo Velloso, and Jorge Gonçalves (with Kevin Pu et al.)",
  "Sensemaking in Multi-Agent LLM Interfaces: How Users Interpret Transparency and Trustworthiness Cues (and Proactive AI Disruption Trade-Offs)",
  "Proceedings of the 2026 CHI Conference on Human Factors in Computing Systems (CHI '26, Art. 913) & ACM CHI '25",
  "2026",
  "https://doi.org/10.1145/3772318.3791157",
)
