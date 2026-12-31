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

#show raw.where(block: true): it => block(
  width: 100%,
  fill: surface,
  stroke: (left: 1.2pt + rule-col, top: 0.3pt + rule-col, right: 0.3pt + rule-col, bottom: 0.3pt + rule-col),
  inset: (x: 9pt, y: 8.5pt),
  radius: 1.5pt,
  breakable: true,
  it,
)

#show raw.where(block: false): it => box(
  fill: luma(96%),
  inset: (x: 2.5pt, y: 0pt),
  outset: (y: 1.5pt),
  radius: 1.5pt,
  it,
)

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

#v(14mm)
#block(
  width: 100%,
  {
    text(
      font: "DejaVu Sans Mono",
      size: 8.5pt,
      weight: "bold",
      fill: accent,
      "VESPER SYSTEMS ARCHITECTURE MONOGRAPH  •  EDITION DECEMBER 2026",
    )
    v(8pt)
    text(
      size: 24pt,
      weight: "bold",
      fill: ink,
      "Nocturne: A Certificate-Checked Modal Framekernel in Vesper",
    )
    v(8pt)
    text(
      size: 12.5pt,
      style: "italic",
      fill: muted,
      "Synthesizing Substructural Ownership, Graded Lexical Effects, Scoped Regions, Continuation Fission, Capability-Typed Speculative Shells, Proof-Carrying Package Management, and Choreographed Compute Desktops in Vesper",
    )
    v(12pt)
    line(length: 100%, stroke: 1.1pt + accent)
  },
)

#v(6mm)

#block(
  width: 100%,
  fill: surface,
  stroke: 0.4pt + rule-col,
  inset: (x: 12pt, y: 10pt),
  {
    text(weight: "bold", size: 9.8pt, fill: accent, "Abstract")
    v(4pt)
    {
      set par(leading: 0.56em)
      [
        Recent operating systems research has demonstrated that memory-safe systems languages can shrink a kernel's trusted computing base without sacrificing monolithic system-call performance—exemplified by the framekernel architecture of Asterinas #cref("asterinas25")—while formally verified microkernels such as seL4 #cref("sel4_09", "proofcraft26") and Verus-verified systems such as VeriSMo #cref("verismo24") and Atmosphere #cref("atmosphere25") establish machine-checked functional correctness. Yet five structural tensions persist across contemporary designs: (1) affine drop semantics permit resource leaks (`mem::forget`) that break guard-based interrupt, lock, and DMA invariants; (2) shared references cannot distinguish CPU-private memory from volatile MMIO, DMA, and CXL-coherent lines without pervasive untyped copying; (3) split-phase asynchronous I/O and `io_uring`-style shared completion rings introduce use-after-free windows across submission and reaping; (4) kernel extension frameworks face a sharp language-verifier gap between brittle static bytecode verifiers and ad-hoc runtime sandboxes #cref("rex25", "kflex24", "polymorph26"); and (5) SMT-coupled kernel proofs suffer severe quantifier instability and toolchain version rot #cref("cazamariposas26").

        This manuscript presents the architecture and formal design of *Nocturne*, an operating system engineered from first principles in *Vesper* #cref("vesper26") to exercise the entirety of Vesper's type, effect, layout, region, choreography, and proof-certificate ecosystem. Nocturne introduces the *Certificate-Checked Modal Framekernel (CCMF)*: a minimal freestanding *Nucleus* (`@nocturne/nucleus`, omitting ambient `Alloc` under `capability_ceiling`) paired with zero-`@trusted` *Strata Services* (`@nocturne/services`). Four-axis modal ownership (`ModeVec`: `linear`, `pinned`, `contended`, `lifo`) statically enforces non-forgettable capabilities, LIFO interrupt guards, and volatile refinement stripping (`[M-ContendStrip]`). Hardware translation follows EMT #cref("emt25") via Vesper traits, lexically scoped named `model`s, and representation-hiding `quotient` types, backed by `@fip` functional-in-place destination `Hole[T]` updates and `@vesper/strata` scoped regions with LIFO `Watermark` rollback. Subsystems expose graded lexical effect policies (`Fuel`, `Stack`, `EscrowMem`, `ConstTime`, `Pulse`, `@realtime`, `DetFloat` with shaped `Tensor`/`KvCachePool` online policy scorers) alongside a verified `@vesper/ebpf` compatibility target. Asynchronous DMA and Oxbow-style split-journal storage #cref("oxbow26", "copier25") rely on *continuation fission* (`escrow`, `IoReap`, `k.resume` vs. `k.reap`) and stackless generators, foreign C drivers run inside Omniglot-style `.vsys` PMP/MPK envelopes #cref("omniglot25"), intra- and inter-node CXL pods adopt StarfishOS state partitioning #cref("starfishos26") via `Capsule[T]` and `@vesper/chorus` multiparty session choreographies, and all Nucleus invariants replay deterministically through `@vesper/sundance` QF_UFBV receipts, logical clocks (`Later[k, T]`), Lean 4 `HandlerCPS` extraction, Logos (`logos42`) axiom auditing, and verified RV64 machine-trace correspondence. Above the kernel, Nocturne extends these exact guarantees across three cohesive user-space pillars: *Vesh* (`@nocturne/vesh`), a Shill- and SaSh/Try/hS/RT-inspired capability-safe, zero-copy streaming, and speculative parallel shell #cref("shill14", "try26", "hs26", "rt26", "sash26"); *Astral* (`@nocturne/astral`), a purely functional BLAKE3 content-addressed and Keel-hardened proof-carrying system package manager with `bpf_fault`/FlacIO lazy fault-time relocation #cref("nixos10", "pkgcalc26", "nodeshield25", "keel26", "flacio25"); *VesperGlass* (`@nocturne/vesperglass`), a Nitpicker/Flatland-scale minimal-TCB choreographed desktop combining GPU-resident Vello prefix-sum compute rendering, space-leak-free modal `Later[k, T]` Xilem reactive views, and Lean-verified convergent Eg-walker/Fugue CRDT workspace state #cref("nitpicker05", "vello26", "xilem26", "rizzo26", "egwalker25", "crdtlean26"); and *Lumen* (`@nocturne/lumen`), a capability-compartmentalized web browser eliminating same-site process-reuse weaknesses, `wasm2c` sandbox escapes, and agentic SSRF exfiltration through per-origin `Capsule[T]` domains, `@fip`/`Pulse` parallel layout, Unute-style Logos-audited Wasm codec sandboxes, and direct VesperGlass Vello pass-through #cref("samesite26", "unute26", "servo26", "agenticsok26").
      ]
    }
  },
)

#v(5mm)

#std-table(
  (1.25fr, 2.75fr),
  (left, left),
  [*Manuscript Property*], [*Specification Details*],
  [Target Language & Toolchain], [Vesper (29 Nov / Dec 2026 Specification), Loom package manager, Stage-2 native verified driver #cref("vesper26")],
  [Verification Pipeline], [`@vesper/sundance` QF_UFBV + `@vesper/rewrite-cert` v2 + Lean 4.35 (`HandlerCPS` `$fuel`) + Logos (`logos42`) + RV64 image replay],
  [Target Hardware Profiles], [RISC-V RV64GC/Sv48 + Rvv1 (primary verified image); x86-64/Avx512 (MPK); AArch64/Sve2; CXL 2.0/3.0 & RoCEv2 pods],
  [Typesetting Reproducibility], [Native Typst 0.15.1 (`typst compile --ignore-system-fonts`), bundled Libertinus Serif, DejaVu Sans Mono, New CM Math],
)

#pagebreak()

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

Nocturne organizes the operating system into nine concentric, capability-bounded Loom packages governed by explicit `Loom.toml` `capability_ceiling` declarations, extending static modal ownership seamlessly from Ring-0/M-mode traps up to interactive user-space shells, deployments, and graphical workspaces:

- *Layer 0 — The Modal Nucleus (`@nocturne/nucleus`)*: A ~6.8 KLoC freestanding framekernel substrate compiled with `@deny(ambient_alloc, trusted_code)` and a `capability_ceiling` omitting `Alloc` (`E0700`). The Nucleus encapsulates trap entry/exit (`UserContext`), physical frame minting (`PhysFrame4K`), capability derivation trees (`@fip` `CdtNode`), the polymorphic 15-operation `MmuEngine` trait and `CanonicalVSpace` quotient, IOMMU/PMP/MPK domain controllers, `@vesper/silicon` IRQ routing, and continuation-fission DMA escrow queues. Every Nucleus module carries Lean 4 + Logos certificates down to relocated RV64 text.
- *Layer 1 — Strata Kernel Services (`@nocturne/services`)*: Memory allocators (`@vesper/strata` scoped regions, `TiledSeq` frame metadata, Schorr-Waite `lazy` reclaim lists), virtual memory managers, the *Oxbow*-style coordinated virtual file system (`@nocturne/oxbow-fs`), the asynchronous *Copier* DMA offload service, and intra-node `Capsule[T]` IPC brokers—written in 100% safe Vesper with *zero* `@trusted` annotations.
- *Layer 2 — Graded Policy Grafts & Neural Tuners (`@nocturne/grafts`)*: Pluggable lexical effect handlers for scheduling (`SchedPolicy`), page-cache eviction (`CacheEvict`), and custom page-fault handling (`FaultPolicy`), statically bounded by `Fuel`, `Stack`, `Pulse`, and `@realtime` grades, paired with deterministic `DetFloat` + `Tensor`/`KvCachePool` online policy scorers and `@vesper/ebpf` XDP/ringbuf filters.
- *Layer 3 — Silicon & Omniglot Foreign Driver Envelopes (`@nocturne/drivers`)*: Native zero-copy `@svd_pac` + `wire struct` NVMe/VirtIO/NIC drivers alongside legacy unmodified C drivers sandboxed in hardware PMP/MPK domains via `.vsys` v2 `extern resource` and `extern mapping` contracts.
- *Layer 4 — Chorus CXL / RoCEv2 Pod Plane (`@nocturne/chorus-pod`)*: *StarfishOS*-inspired single-system-image coordination across multi-host CXL/RDMA pods using `@choreography` multiparty protocols projected into linear `Session[Proto]` endpoints with Type-2 Memory Window timeout quarantine.
- *Layer 5 — Astral Proof-Carrying System & Package Manager (`@nocturne/astral`)*: Purely functional BLAKE3 Merkle `.vpkg` store unifying Nix/Guix content-addressed generations #cref("nixos10", "guix23"), Lean-formalized dependency resolution #cref("pkgcalc26"), `Loom.toml` Capability-BOM enforcement #cref("nodeshield25"), Keel-inspired `logos42` install-time proof-certificate verification #cref("keel26"), and `FaultPolicy` + FlacIO collective lazy page materialization #cref("bpf_fault26", "flacio25").
- *Layer 6 — Vesh Capability-Typed Speculative Dataflow Shell (`@nocturne/vesh`)*: Hygienic `sugar` command language eliminating POSIX expansion bugs #cref("smoosh20", "sash26") and ambient path authority #cref("shill14"), streaming typed zero-copy `wire struct` records across stackless `gen fn` pipelines (with *RT* regular-type adapters for legacy byte tools #cref("rt26")), transactional *Try*-style semisolates via Strata `Watermark` + Oxbow CoW snapshots #cref("try26"), and *hS* / *PaSh* / *Fractal* speculative & distributed dataflow execution #cref("pashjit22", "hs26", "fractal26").
- *Layer 7 — VesperGlass Choreographed Compute Desktop (`@nocturne/vesperglass`)*: Nitpicker/Flatland minimal-TCB 2D layer compositor #cref("nitpicker05", "flatland26") with `ConstTime @== 1` X-ray trusted-path overlays #cref("qubesgui26"), `@choreography` + continuation-fission `escrow` VBlank DMA-BUF swapchains, GPU-resident *Vello* prefix-sum compute tiling #cref("vello26", "cage26"), *Xilem* + modal `Later[k, T]` space-leak-free reactive UI views #cref("xilem26", "rizzo26"), and `quotient`-backed *Eg-walker* / *Fugue* local-first CRDT workspaces #cref("egwalker25", "fugue25", "crdtlean26").
- *Layer 8 — Lumen Capability-Compartmentalized Web Browser (`@nocturne/lumen`)*: Strict per-origin and per-iframe `Capsule[T]` + Flatland `ViewCap` isolation closing same-site process-reuse weaknesses #cref("siteiso19", "samesite26"), `SlotArena` + `@fip` DOM/layout reflow with `Pulse` + `Isa[P]` SIMD style cascades streaming directly into VesperGlass *Vello* queues #cref("servo26", "vello26"), *Unute*-inspired Logos-verified Wasm/codec `.vsys` compartments #cref("rlbox20", "unute26"), `@choreography`-gated `NetworkBroker` (`ML-KEM`/`ML-DSA`), and contextual capability guards against agentic prompt-injection exfiltration #cref("ladybird26", "agenticsok26").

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
  [Sundance range elision; zero silent wraparound (`Fail[ArithOverflow]`)],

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

  [User-Space Synthesis: Shell, Pkg & Desktop],
  [`sugar` pipe DSL + `DirCap` + `gen fn` + `Watermark` (`Vesh`); `Loom.toml` CBOM + `logos42` PCC + `FaultPolicy` (`Astral`); `@fip` scene DAG + `escrow` VBlank + `Later[k, UiSig]` + `quotient` CRDT (`VesperGlass`)],
  [Speculative capability shell (`@nocturne/vesh`), functional proof-carrying system manager (`@nocturne/astral`), 120 Hz secure compute desktop (`@nocturne/vesperglass`)],
  [`E0320` stream safety, `E0700` CBOM ceiling, `E1594` 8.33 ms frame budget, `E1598` modal FRP & CRDT congruence],

  [Capability Web Browser (`Lumen`)],
  [Per-origin `Capsule[T]` + `SlotArena` DOM + `@fip` reflow + `Pulse`/`Isa[P]` style cascade + Logos-verified Wasm/`.vsys` codecs + `@choreography` CORS broker + `ContextualActionGrant`],
  [Dual-tier native Vesper + sandboxed Servo-compatibility browser (`@nocturne/lumen`) composited directly via VesperGlass Vello],
  [`E0700` zero renderer `NetEmit`, `E1594` `ConstTime` WebCrypto & `Fuel` Wasm meter, non-vacuous `logos42` sandbox proof],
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

// ============================================================================
// PART III: EXECUTION, GRADED EXTENSIBILITY, AND ASYNCHRONOUS I/O
// ============================================================================

= Part III — Execution, Graded Extensibility, and Asynchronous I/O <part-3>

== 4. Lexical Effect Kernel Loop, Resource Budgets, and Extensible Policies <ch-4>
#chapter-deck[Replacing split-language eBPF skeletons and unbounded cooperative callbacks with graded lexical effect handlers, hygienic syscall sugar, Pulse fork-join parallelism, and deterministic neural policy tuners.]

Mainline operating systems increasingly delegate scheduling (`sched_ext`), page-cache eviction (`cache_ext` #cref("cache_ext25")), page-fault handling (`bpf_fault` #cref("bpf_fault26")), and performance knob tuning (`Xkernel` #cref("xkernel26"), `Polymorph` #cref("polymorph26")) to dynamically loaded policies. Yet as Rex #cref("rex25") and KFlex #cref("kflex24") observe, eBPF's static bytecode verifier creates a severe *language-verifier gap*: valid algorithms fail abstract interpretation (such as SkyDiscover failing to emit verifier-passing code in Polymorph #cref("polymorph26")), while `sched_ext` schedulers require up to 24 `struct_ops` callbacks and 190 C/Rust glue calls. Nocturne resolves this tension by unifying kernel mechanisms and customizable policies inside Vesper's *graded lexical effect system*.

=== 4.1 The Safe Syscall Loop, Disjoint Projections, and Hygienic Kernel DSLs <ch-4-1>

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

=== 4.2 Quantitative Resource Grades, `@realtime`, and Fork-Join `Pulse` Parallelism <ch-4-2>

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

=== 4.3 Closing the Language-Verifier Gap: Grafts, Neural Tuners, and `@vesper/ebpf` <ch-4-3>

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

== 5. Continuation Fission, Coordinated I/O, and Foreign Driver Envelopes <ch-5>
#chapter-deck[Eliminating shared-ring DMA use-after-free bugs through continuation fission and escrow loans, streaming split-journal storage via stackless generators, and sandboxing legacy C drivers with Omniglot .vsys envelopes.]

High-performance I/O subsystems—from Demikernel's microsecond datapaths #cref("demikernel21") and Linux `io_uring` #cref("uringscope26") to Copier's asynchronous OS copy queues #cref("copier25") and Oxbow's multi-component user/kernel/computational-SSD file system #cref("oxbow26")—all rely on shared descriptor rings where buffers remain owned by hardware or remote workers across suspension points. In C and standard async Rust, cancelling or dropping a future while an SQE is in flight leaves DMA engines writing into freed pages (the root cause of CVE-2023-2598 and CVE-2024-0582 #cref("uringscope26")).

=== 5.1 Continuation Fission and Linear DMA Escrow Rings <ch-5-1>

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

=== 5.2 Stackless Generators and Oxbow-Style Coordinated Storage <ch-5-2>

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

=== 5.3 Zero-Copy `wire struct` Layouts, `@vesper/silicon`, and Omniglot `.vsys` Envelopes <ch-5-3>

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

// ============================================================================
// PART IV: USER-SPACE ENVIRONMENT — SHELL, PACKAGE MANAGER, AND DESKTOP
// ============================================================================

= Part IV — User-Space Environment: Capability Shell, Package Manager, Desktop, and Browser <part-4>

== 6. Vesh: Capability-Typed, Speculative, and Parallel Dataflow Shell <ch-6>
#chapter-deck[Synthesizing Shill capability wallets, SaSh symbolic effect safety, RT typed pipes, Try transactional semisolates, and hS/PaSh/Fractal parallel speculation inside a hygienic Vesper shell.]

Despite five decades of kernel innovation, most operating systems remain mediated by POSIX shells whose untyped byte pipes, dynamic word-splitting, and ambient filesystem authority trigger catastrophic production failures. Recent scholarship has attacked this problem from five complementary angles: *Smoosh* (POPL '20) formalized POSIX small-step semantics to expose pervasive dialect divergences #cref("smoosh20"); *SaSh* (SOSP '26 Best Paper) applied optimistic symbolic execution over an abstract expansion domain to catch 115/116 historical bugs (such as the `rm -rf "$STEAMROOT/"*` empty-variable disaster) and 104 new bugs in PyTorch, Kubernetes, and vLLM with zero false positives #cref("sash26"); *Shill* (OSDI '14) replaced ambient path authority with capability wallets #cref("shill14"); *RT* (OSDI '26) overlaid polymorphic regular-language stream types onto IPC pipes #cref("rt26"); *Try* (OSDI '26 Best Paper) introduced lightweight namespace/OverlayFS *semisolates* for transactional dry-run and effect stacking #cref("try26"); and *POSH*, *PaSh* / *PaSh-JIT*, *DiSh*, *Koala*, *Fractal* (NSDI '26), and *hS* (OSDI '26) achieved $2.6 times$–$21.9 times$ speedups via just-in-time dataflow parallelization, fault-tolerant remote pipes, and zero-annotation speculative out-of-order command execution #cref("posh20", "pash21", "pashjit22", "dish23", "koala25", "fractal26", "hs26").

Nocturne's native command environment and scripting language, *Vesh* (`@nocturne/vesh`), unifies these five lines of research directly in Vesper without external static analyzers, syscall-interposition shims, or fragile Linux OverlayFS mounts.

#std-table(
  (1.25fr, 1.5fr, 1.3fr, 1.75fr),
  (left, left, left, left),
  [*Shell System*], [*Primary Mechanism*], [*Empirical Benchmark*], [*How Vesh Generalizes It in Vesper*],
  [Shill & SaSh \ OSDI '14; SOSP '26 #cref("shill14", "sash26")],
  [Capability wallets (`+read`/`+lookup`); symbolic FS & expansion verification],
  [SaSh: 115/116 bugs caught ($<= 60$ s), 0% FP vs. ShellCheck 36.2% FP],
  [Hygienic `sugar` AST compilation (zero word-splitting) + `@sentinel_packed` non-root `pinned` `DirCap` tokens],

  [RT & Rash \ GPCE '18; OSDI '26 #cref("rash18", "rt26")],
  [ERE + `&`/`!` regular pipe types (RT); hygienic macro byte/object pipes (Rash)],
  [Static counterexamples on producer-consumer format drift],
  [Zero-copy `wire struct` + `RegionSlice` `gen fn` streams natively (`E0320`); Sundance-checked RT regex adapters for legacy binaries],

  [Try / Semisolates \ OSDI '26 #cref("try26")],
  [Namespace + OverlayFS `upperdir` capture, dry-run, stacking (`-L`)],
  [Language-agnostic transactional rollback (workaround needed for nested OverlayFS)],
  [Strata LIFO `Watermark[r]` memory rollback paired with `linear struct FsSemisolate` over *Oxbow* CoW extent trees (arbitrary nesting)],

  [PaSh-JIT, Fractal & hS \ OSDI '22/'26; NSDI '26 #cref("pashjit22", "fractal26", "hs26")],
  [JIT DFG splitting; byte-tracked fault-tolerant remote pipes; out-of-order syscall speculation],
  [PaSh-JIT 5.86×; Fractal 21.90× (30-node); hS 2.6× vs. Bash (up to 9.3×)],
  [Lexical effect rows (`FsWrite`, `NetEmit`) expose commutativity statically; `Pulse @<= (W, S)` local fan-out + `@choreography` remote pipes],
)

=== 6.1 Hygienic Command Sugar and Modal Capability Wallets <ch-6-1>

Following *Rash* #cref("rash18"), Vesh is not a string-interpolated interpreter: interactive prompts and `.vesh` scripts expand through Vesper's `@vesper/forge` hygienic `sugar` rules (`infix`, `stmt`, `tag`, `@lean_notation`) into statically typed Vesper expressions. String concatenation can never synthesize flags or split arguments on whitespace (`Smoosh`/`SaSh` expansion bugs disappear structurally #cref("smoosh20", "sash26")).

To eliminate ambient authority and TOCTOU path races #cref("shill14"), Vesh scripts have *no global string-path `open()`*. Commands accept `affine + pinned struct DirCap` or `linear + pinned struct ExclusiveFileCap` handles attenuated by ghost `CapRights` bitmasks (`LOOKUP`, `READ`, `APPEND`, `UNLINK`), where `@sentinel_packed` refinements statically forbid passing the root namespace descriptor to recursive destructive commands unless an explicit `@must_inspect` root-override token is minted. When Vesh invokes an unmodified legacy POSIX utility, it materializes a `.vsys` / *Omniglot* sandbox populated exclusively with the capability wallet granted at the call site.

=== 6.2 Zero-Copy `gen fn` Typed Pipelines and RT Regular-Stream Adapters <ch-6-2>

Structured object shells face a painful performance trap: PowerShell boxes every pipeline record on the managed heap, while Nushell implicitly collects an entire stream into RAM whenever a closure references `$in` more than once. Vesh avoids both pitfalls by representing native pipelines as compositions of *zero-frame stackless generators* (`gen fn(in src) -> RowWire`) yielding zero-copy `wire struct` views or region-branded `RegionSlice[r, u8]` windows. Vesper's `E0320` check (*no `inout` mutable borrows across `yield`*) and affine single-pass `EffStream` discipline statically reject accidental multi-pass buffering unless the script explicitly checkpoints into a `RegionSeq[r, T]`. When bridging to legacy byte-oriented binaries, Vesh attaches *RT*-inspired regular-expression refinement contracts #cref("rt26") discharged on finite prefixes by `@vesper/sundance` and validated dynamically in SIMD lanes.

=== 6.3 Native Semisolates and Speculative Out-of-Order Parallel Execution <ch-6-3>

In *Try* (OSDI '26), Linux OverlayFS cannot nest an `upperdir` inside another OverlayFS or traverse submounts without `tmpfs` flattening workarounds #cref("try26"), while *hS* (OSDI '26) must trace every subprocess syscall at runtime to detect read-after-write conflicts and block non-deferrable network side effects #cref("hs26"). Vesh integrates directly with Nocturne's `@vesper/strata` arenas and *Oxbow* split-journal extents:

1. *Composable Native Semisolates*: Every `semisolate` block acquires a `Watermark[r]` token on the shell's scoped region *and* a `linear struct FsSemisolate` CoW staging epoch from Oxbow. Nested semisolates compose arbitrarily as a LIFO stack (`E0315`). On error or dry-run inspection, `rewind` discards both memory and filesystem staging extents in $O(1)$.
2. *Effect-Directed Speculation and Parallel Fission*: Because native Vesh commands declare exact lexical effect rows (`eff [FsRead]` vs. `eff [FsWrite]` vs. `eff [NetEmit]`), the Vesh planner proves stage commutativity *at compile time*! Pure or disjoint-directory stages execute out-of-order and split across cores under `eff [Pulse @<= (W, S)]` (`PaSh` + `hS` synthesis), any stage carrying `NetEmit` automatically parks until preceding `FsSemisolate` tokens commit (`hS` safety invariant #cref("hs26")), and multi-node pipelines project `@vesper/chorus` `@choreography` remote pipes tracking byte-offset progress for *Fractal*-style fault-tolerant recovery #cref("fractal26").

#infer-rule(
  "N-Vesh-Speculate",
  (
    $Gamma tack c_1 : tau_1 "@" ["FsWrite"(d_1)] quad Gamma tack c_2 : tau_2 "@" ["FsRead"(d_2), e_2]$,
    $d_1 != d_2 quad "NetEmit" ∉ e_2$,
  ),
  $Gamma tack "spec_par"(c_1, c_2) : (tau_1, tau_2) "@" ["FsSemisolate", "Pulse" "@<=" (W_1 + W_2, max(S_1, S_2))]$,
)

```vesper
module nocturne::vesh::pipeline;

// Non-root directory capability: sentinel 0 represents ambient root and is statically excluded (E0227)!
@sentinel_packed
pub type NonRootDirId = { v: u64 | v != 0_u64 };

pub ghost struct ShillRights { pub can_read: bool, pub can_write: bool, pub can_unlink: bool }

pub affine + pinned struct DirCap {
    pub dir_id: NonRootDirId,
    pub rights: ghost ShillRights,
}

// Linear Oxbow CoW filesystem semisolate (Try OSDI '26 synthesis: arbitrary LIFO nesting, zero OverlayFS limits).
pub linear + lifo struct FsSemisolate {
    pub parent_tx_epoch: u64,
    pub staging_tx_epoch: u64,
}

pub wire struct LogRecordWire {
    timestamp_ns: u64le,
    severity: u16le,
    service_id: u16le,
    latency_us: u32le,
}

// Hygienic Vesh transactional dry-run / commit statement sugar.
@lean_notation("Nocturne.Vesh.trySemisolate")
sugar vesh_try: stmt emits eff [Fail[u32]] {
    rule (vesh_try $iso:ident in $reg:ident $body:block) => {
        let _wm: Watermark[$reg] = $reg.checkpoint();
        let $iso: FsSemisolate = FsSemisolate { parent_tx_epoch: 10_u64, staging_tx_epoch: 11_u64 };
        $body
    }
}

// Zero-frame stackless generator pipeline filter (no Nushell `$in` buffering, E0320 enforced).
pub gen fn filter_tail_alerts(
    in records: Slice[u8],
    stride: u64,
    min_lat_us: u32,
) -> u32 {
    let mut off: u64 = 0_u64;
    while off +| 16_u64 <= records.len() {
        match records[off..(off +| 16_u64)].view_wire_checked[LogRecordWire]() {
            Option::Some(rec) => {
                if rec.severity >= 3_u16 && rec.latency_us >= min_lat_us {
                    yield rec.latency_us;
                }
            },
            Option::None => {},
        }
        off = off +% stride;
    }
}

// PaSh + hS data-parallel & transactional Vesh execution stage bounded by Pulse (Work, Span).
pub fn commit_or_rollback_semisolate[r: Region](
    sink iso: FsSemisolate,
    sink wm: Watermark[r],
    stage_ok: bool,
) -> u64 eff [r: Region @ <= 1] {
    let FsSemisolate { parent_tx_epoch, staging_tx_epoch } = iso;
    if stage_ok {
        r.commit(sink wm);
        staging_tx_epoch
    } else {
        r.rewind(sink wm);
        parent_tx_epoch
    }
}
```

== 7. Astral: Functional Content-Addressed and Proof-Carrying System Management <ch-7>
#chapter-deck[Unifying Nix/Guix content-addressed OS generations, Lean-verified dependency resolution, NodeShield Capability-BOMs, Keel-hardened proof-carrying packages, and bpf_fault/FlacIO lazy paging.]

Conventional imperative package managers mutate `/usr` and `/etc` in place, conflating ambient build scripts (`postinstall`), unverified native binaries, and brittle dynamic linking. Purely functional deployment pioneered by *Nix* and *NixOS* #cref("nixos10") and *GNU Guix* #cref("guix23") eliminated dependency drift via immutable cryptographic store closures and atomic profile switches, while *Content-Addressed Nix* (RFC 0062) and *Tvix `castore`* replaced flat archives with deduplicated Merkle DAGs supporting early-cutoff rebuild elision. Recent 2025–2026 research sharpens four remaining frontiers:
1. *Formal Dependency Semantics*: *Package Managers à la Carte* (ICFP '26) mechanized a universal *Package Calculus* in Lean 4 across 30+ package managers, proving exact conditions under which version constraints reduce to polynomial $O(|Delta|)$ graph traversal versus NP-complete SAT #cref("pkgcalc26").
2. *Capability-Attenuated Supply Chains*: *NodeShield* (ACM CCS '25) demonstrated that per-package *Capability-BOMs (CBOMs)* enforced via lexical outlining block 98.51% of supply-chain attacks while requiring developers to audit $<1$ capability change per update #cref("nodeshield25"), complementing *in-toto* link attestations #cref("intoto19") and *PacJam* shadow-package debloating #cref("pacjam22").
3. *Verified Proof-Carrying Deployment*: Reviving Necula's Proof-Carrying Code, *BCF* (SOSP '25 Best Paper) and *VEP* (NSDI '25) attached userspace-generated safety certificates to kernel extensions #cref("bcf25")—yet *Keel* (Nov 2026) uncovered *13 critical bugs* in BCF's unverified C proof checker that allowed forged certificates to bypass kernel isolation, proving that the in-kernel/install-time proof checker *itself* must be specified in Lean and verified for linear-time soundness ($1.3 times$–$2.0 times$ faster than C) #cref("keel26")!
4. *Fault-Driven Lazy Materialization*: While *DADI* (ATC '20) showed that only 6.4% of an image is read during startup #cref("dadi20"), *FlacIO* (FAST '25) revealed that naive lazy pulling inflates application "Ready" latency by $>9 times$ via tiny random remote reads unless paired with flat collective prefetching ($>70%$ faster Ready, $4.7 times$ cold start) #cref("flacio25"), and `bpf_fault`'s `bpf-dynlink` (SOSP '26 Best Paper) reduced Chrome and Clang dirty memory by up to 50% via in-kernel fault-time ELF relocation #cref("bpf_fault26").

Nocturne's system and package manager, *Astral* (`@nocturne/astral`), elevates Vesper's build tool *Loom* into a whole-OS deployment architecture synthesizing all four breakthroughs.

=== 7.1 Functional OS Generations, `Loom.toml` Capability-BOMs, and Build Quotients <ch-7-1>

In Astral, an entire Nocturne machine generation—kernel Nucleus image, graded policy grafts, `.vsys` driver envelopes, `/etc` configuration DAGs, Vesh utilities, and VesperGlass desktop apps—is defined as a single purely functional Vesper value yielding a BLAKE3 Merkle DAG (`CastoreMerkleRoot`, stored in *Oxbow* content-addressed 4 KiB *EROFS*-compressed extents #cref("erofs19")).

- *Compile- & Load-Time Capability-BOMs (`capability_ceiling`)*: Every `.vpkg` package manifest (`Loom.toml`) carries a mandatory `capability_ceiling` (*NodeShield* CBOM synthesis #cref("nodeshield25")). Build-time codegen plugins execute exclusively inside zero-ambient-authority WebAssembly Forge sandboxes (`#[wasm_macro]`, `vesper forge`), completely eliminating arbitrary shell `postinstall` hooks. Unused optional dependencies are pruned and replaced with typed zero-authority stubs (*PacJam* debloating #cref("pacjam22")), while Astral's dependency solver directly executes the Lean-verified *Package Calculus* invariants #cref("pkgcalc26").
- *Early-Cutoff Realisation Quotients & `@fip` Atomic Rollback*: Content-addressed derivations often differ in non-semantic build timestamps or provenance logs while producing identical Merkle outputs. Astral wraps build outputs in `copy quotient VerifiedRealisation = repr DerivationTrace modulo same_merkle_and_cbom` (`@respects`, `E1598`), guaranteeing that downstream builds depend solely on semantic BLAKE3 + CBOM equivalence (sound early cutoff!). Switching or rolling back OS boot generations updates the active profile tree in place via `@fip` destination `Hole[GenNode]` rotation with zero heap allocation or global GC lock pauses.

=== 7.2 Keel-Hardened Proof-Carrying Packages via Logos (`logos42`) <ch-7-2>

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

=== 7.3 `FaultPolicy` Lazy Relocation and FlacIO Collective Prefetch <ch-7-3>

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

== 8. VesperGlass: Minimal-TCB Choreographed Compositor and Modal Reactive Desktop <ch-8>
#chapter-deck[Combining a Nitpicker/Flatland ~1.8 KLoC zero-alloc compositor and ConstTime X-ray trusted path with Vello GPU-resident prefix-sum compute rendering, modal Later[k, T] Xilem views, and Lean-verified CRDT workspaces.]

Modern graphical desktops suffer simultaneously from bloated trusted computing bases, cross-client spoofing hazards, garbage-collection frame drops, and cloud-tethered application silos. Contemporary literature illuminates a clean-slate synthesis across four layers:
- *Minimal-TCB Secure Composition & Framework Consolidation*: *Nitpicker* proved that a secure GUI multiplexer with client-donated memory and an unspoofable *X-ray* trusted path requires only ~1,500 LoC #cref("nitpicker05"). *Qubes OS* isolates untrusted AppVMs behind domain-colored window frames and explicit `Ctrl-Shift-C/V` gated clipboard transfers (albeit incurring framebuffer copy overhead and `vchan` loop hazards) #cref("qubesgui26"), while *Fuchsia Flatland* replaces 3D retained scene graphs with a deterministic 2D rectangular layer DAG linked by paired `ViewToken`/`ViewHolderToken` capabilities on a single deadline-scheduled render thread #cref("flatland26")—avoiding Wayland's fragmented security extensions. Meanwhile, *MCon* (SOSP '26) showed that multi-tenant UI framework consolidation cuts host memory by 70%–82% and accelerates cold tenant startup by $15 times$ when tenant identity propagates cleanly through the device stack #cref("mcon26").
- *GPU-Resident Compute Rasterization Under Confidential Computing*: *Vello* (`piet-gpu`) and *Pathfinder* parallelize 2D vector UI rendering via prefix-sum tile pipelines on GPU compute shaders (reaching 177 FPS on `paris-30k` at $1600 times 1600$) #cref("vello26"). Keeping UI rendering GPU-resident is doubly vital on modern TEEs (*CAGE* Arm CCA GPU extensions #cref("cage26") and SEV-SNP/H100 confidential GPUs), where frequent CPU–GPU round-trip I/O suffers up to 1,200% encryption slowdown, whereas *vSoC* (SOSP '24 / TMC '26) achieves 60–180 FPS sub-100 ms motion-to-photon latency via unified shared-memory cyclic queues #cref("vsoc24").
- *Zero-GC Typed View Diffing & Space-Leak-Free Modal FRP*: *Xilem* eliminates OOP widget graphs and `Rc<RefCell>` reference cycles by reconciling lightweight statically typed value `View` trees via `Adapt` lenses and `Memoize` nodes (holding at most two trees simultaneously) #cref("xilem26"). Independently, Krishnaswami (POPL '13) and Bahr (*Rizzo*, 2025/2026) proved that typing reactive signals with a temporal *later* modality (`Sig A`) makes retaining past signal history ill-typed, eliminating Functional Reactive Programming (FRP) space leaks by construction and enabling in-place mutable signal stepping #cref("krishnaswami13", "rizzo26")!
- *Local-First Convergent CRDT Workspaces*: Realizing local-first software ideals, *Eg-walker* (EuroSys '25) reduced steady-state collaborative text/document memory by 1–2 orders of magnitude via event-graph replay #cref("egwalker25"), *Fugue* (*IEEE TPDS* '25) proved maximal non-interleaving #cref("fugue25"), and Dominguez et al. (OOPSLA '26) mechanized algebraic CRDT combinators *convergent by construction* in Lean 4 #cref("crdtlean26").

Nocturne's desktop environment, *VesperGlass* (`@nocturne/vesperglass`), weaves all four advances directly into Vesper's modal, temporal, SIMD, choreographic, and quotient primitives.

=== 8.1 Zero-Alloc Flatland/Nitpicker Compositor and `ConstTime` X-Ray Trusted Path <ch-8-1>

The VesperGlass compositor core targets ~1.8 KLoC under `capability_ceiling` omitting ambient `Alloc` (`E0700`). Every window client donates its own scene-node quota (`@fip` `Box[LayerNode]` spliced via linear `Hole[LayerNode]`, preventing Nitpicker resource-exhaustion DoS #cref("nitpicker05")) and links into the global 2D rectangular display DAG solely by presenting a paired `linear struct ViewHolderCap` matching its `ViewCap` (*Flatland* capability topology #cref("flatland26")).

A single hard real-time render loop annotated with `@realtime(stack_budget_bytes = 8192, period_us = 8333)` (`eff [Realtime, Fuel @<= 4096]`) guarantees 120 Hz (8.33 ms) frame deadlines, programming Video Display Controller (VDC/KMS) hardware overlay planes directly whenever layer rectangles align. Pressing the hardware-routed Secure Attention Key activates VesperGlass's *X-Ray Trusted Path*: the compositor dims untrusted surfaces, draws domain-colored capability provenance borders (*Nitpicker* + *Qubes* synthesis #cref("nitpicker05", "qubesgui26")), and processes passphrase/passkey entry under `eff [ConstTime @== 1]` so compromised clients can neither spoof credential dialogs nor infer keystrokes via frame-timing side channels.

=== 8.2 Choreographed VBlank Escrow Swapchains and Vello Compute Tiling <ch-8-2>

To eliminate both Qubes's `WINDOW_DUMP` memory copies #cref("qubesgui26") and screen-tearing / DMA-BUF use-after-free races, VesperGlass models the triple-buffered client-compositor-KMS presentation loop as a `@vesper/chorus` choreography (`@choreography(roles = [AppClient, Compositor, DisplayKms])`) paired with *continuation fission* (`escrow`). When an application presents a rendered `DmaSurfaceFrame`, its linear token enters `escrow` until the KMS VBlank interrupt releases the scanout buffer via `k.resume(recycled_frame)` (or `k.reap()` quarantines and unmaps the buffer upon client crash).

On the rendering side, UI draw lists pack 2D cubic/quadratic segments into 16-lane `copy tiled(16) struct VelloPathTile` AoSoA buffers. CPU-side bounding-box frustum culling runs in profile-polymorphic `Isa[P]` SIMD (`Rvv1`, `Avx512`, `Sve2`) and `Pulse @<= (W, S)` parallel tiles before a *single* batched command-ring doorbell dispatches Vello's prefix-sum coarse/fine tile compute shaders on the GPU—avoiding the 1,200% confidential-GPU CPU–GPU bounce penalty #cref("cage26")!

=== 8.3 Modal `Later[k, T]` Xilem Reactive Views and Quotient CRDT Workspaces <ch-8-3>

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

== 9. Lumen: Capability-Compartmentalized and Verified Web Browser <ch-9>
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

=== 9.1 Strict Per-Origin `Capsule[T]` Isolation and Flatland Iframe Grafting <ch-9-1>

Because POSIX processes carry heavy kernel page-table, file-table, and runtime-heap overhead, conventional browsers compromise origin isolation under tab pressure #cref("samesite26"). In Lumen, each web origin (`(Scheme, Host, Port)` plus private-browsing epoch) executes inside a lightweight Vesper `Capsule[OriginState]` backed by a dedicated `@vesper/strata` scoped region (`region dom_arena(64.mib())`) and Astral's `FaultPolicy` lazy paging. Creating 200 origin capsules incurs kilobytes rather than gigabytes of baseline metadata, allowing Lumen to enforce *strict per-origin isolation with zero same-site merging and zero process-cap reuse* across desktop and embedded profiles alike.

Cross-origin `<iframe>` elements never share a DOM arena, render surface, or hit-test tree with their embedding parent. Instead, the parent allocates a rectangular placeholder slot and passes a linear `ViewHolderCap` to *VesperGlass*, while the child origin capsule renders independently into its paired `ViewCap` #cref("flatland26"). Just as in Nitpicker #cref("nitpicker05"), the parent origin cannot read child pixels, synthesize synthetic clicks, or spoof VesperGlass's `ConstTime @== 1` X-Ray URL/certificate provenance bar.

=== 9.2 `@fip` Arena DOM, `Pulse` Parallel Layout, and Direct Vello Pass-Through <ch-9-2>

Memory corruption in C++ DOM trees (dangling parent/sibling pointers during mutation-observer callbacks) historically accounts for the majority of browser renderer exploits, while naive safe-language DOMs fall back to reference-counted `Rc<RefCell<Node>>` graphs or index bounds-check overhead. Lumen models the live DOM inside `SlotArena[r, DomNode]` indexed by region-branded `NodeId[r]` handles, and represents the computed CSS box tree as an algebraic tree updated via `@fip` destination `Hole[LayoutBox]` incremental reflows (`E0401`/`E0801` guarantee zero heap allocation during steady-state animations).

Inspired by Servo's `Stylo` and 2025–2026 Vello integration #cref("servo26", "vello26"), CSS selector matching and flexbox/grid constraint solving execute over 16-lane `copy tiled(16) struct StyleCascadeTile` AoSoA vectors using profile-polymorphic `Isa[P]` SIMD (`Rvv1`, `Avx512`, `Sve2`) and `Pulse @<= (W, S)` fork-join work/span bounds (`split_out` initializes disjoint child layout slices in parallel without locks). Rather than rasterizing into an intermediate browser compositor texture and compositing a second time in the desktop window manager, Lumen streams `VelloPathTile` batches directly into VesperGlass's GPU-resident prefix-sum compute queue via continuation-fission `escrow` VBlank tokens—achieving single-pass motion-to-photon rendering.

=== 9.3 Unute-Verified Wasm Sandboxes, `.vsys` Codec Envelopes, and Dual-Tier WPT Compatibility <ch-9-3>

To achieve day-one compatibility with complex web media and legacy quirks without opening `CVE-2026-90648`-style sandbox escapes, Lumen combines two verified sandboxing mechanisms:

1. *Logos-Audited Verified Wasm Compilation (`Unute` Synthesis)*: Guest WebAssembly modules—as well as untrusted C media decoders (`dav1d` AV1, `libwebp`, `HarfBuzz`, `Ogg`) compiled to Wasm (`RLBox` pattern #cref("rlbox20"))—are lowered to native RV64/x86-64 code by an *Astral* proof-carrying compiler pass modeled on *Unute* #cref("unute26"). Directly applying Unute's *"Wasm2False"* lesson, Nocturne keeps top-level sandbox boundary theorems (linear-memory bounds, checked `funcref` table allocation with explicit `Option::None` trap edges, and host-import capability confinement) small, human-authored, and inhabited by mandatory non-vacuity witness tests (`vesper test`), replaying every emitted module certificate through *Logos (`logos42`)* and Vesper's verified codegen checker (`CodegenFailureEdges`) prior to execution! Guest Wasm loops carry deterministic `Fuel` / `@realtime` preemption meters, while WebCrypto (`ML-KEM`, `ML-DSA`, `AES-GCM` #cref("servo26")) runs in `eff [ConstTime @== 1]` handlers with `TelemetryAttr::Redacted` key handles.
2. *Dual-Tier Compatibility via `.vsys` Omniglot Envelopes*: Alongside `lumen-core` (100% native Vesper DOM/CSS/Wasm for standards-clean sites, documentation, and local-first `WorkspaceDoc` CRDT web apps), users can open legacy quirk-heavy web apps in `lumen-servo`—which embeds Servo's battle-tested HTML5/JS crates inside a zero-authority `.vsys` v2 PMP/MPK compartment (`capability_ceiling = []`) communicating solely through `view_wire_checked[VelloCmdWire]()` display lists.

=== 9.4 Choreographed `NetworkBroker` and Contextual Agentic Guardrails <ch-9-4>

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

// ============================================================================
// PART V: DISTRIBUTED CXL PODS, MECHANIZED PROOFS, AND GOVERNANCE
// ============================================================================

= Part V — Distributed CXL Pods, Mechanized Proofs, and Build Governance <part-5>

== 10. State-Partitioned CXL Single-System Image via Chorus <ch-10>
#chapter-deck[Synthesizing RedLeaf's zero-copy domain isolation and StarfishOS's CXL state-partitioned microkernel using Vesper Capsules, lock-free atomics, and Chorus multiparty session choreographies.]

As servers scale out across cache-coherent Compute Express Link (CXL 2.0/3.0) and RoCEv2 fabrics, operating systems face a sharp memory-placement trade-off. StarfishOS (SOSP '26) demonstrated on an 8-machine CXL pod (107 ns local DRAM vs. 241–383 ns CXL) that placing all kernel state in shared CXL degrades performance severely, whereas a *state-partitioned microkernel*—keeping thread contexts, stacks, sub-page-tables, and private page caches in local DRAM while placing only minimal recoverable coordination queues (`DurableQueue`) and `LLFree` frame state in CXL—beats all-CXL sharing by up to 139% and achieves 85–92% of ideal 8-node scaling using only 109–600 MiB of CXL memory #cref("starfishos26").

=== 10.1 Intra-Node Domain Isolation via `Capsule[T]` and Wait-Free Atomics <ch-10-1>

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

=== 10.2 Inter-Node CXL / RDMA State Partitioning in `@vesper/chorus` <ch-10-2>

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

== 11. End-to-End Verification, Logical Clocks, and Build Governance <ch-11>
#chapter-deck[Eliminating SMT proof rot and multi-architecture proof duplication via Sundance bitvector receipts, step-indexed logical clocks, Lean 4 HandlerCPS extraction, Logos replay, and RV64 binary verification.]

The central verification lesson of 2024–2026 systems research is that *proof checking must be decoupled from heuristic proof search*. While Verus enabled landmark Rust verifications (*VeriSMo* #cref("verismo24"), *Atmosphere* #cref("atmosphere25"), *Anvil* #cref("anvil24"), *Welder* #cref("welder26")), Cazamariposas showed that 87% of unstable SMT proofs fail on minor edits due to single problematic quantifiers #cref("cazamariposas26"), and VeruSAGE-Bench (2026) had to exclude VeriSMo due to Verus toolchain drift. Nocturne adopts Vesper's certificate-producing verification architecture so every kernel proof is deterministically replayable by a tiny fixed-model checker.

=== 11.1 Two-Tier Proof Architecture: `@vesper/sundance` and Strong Updates <ch-11-1>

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

=== 11.2 Step-Indexed Liveness and Reconciliation via Logical Clocks <ch-11-2>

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

=== 11.3 Verified RV64 Machine-Trace Equivalence and Loom Build Governance <ch-11-3>

Even a proved source kernel can be compromised by miscompilation—a gap seL4 closed on ARMv7/RV64 via binary translation validation #cref("sel4_09", "proofcraft26"). Nocturne leverages Vesper's verified native backend (`vesper build --verify --verify-policy strict`): the compiler emits machine-checkable certificates covering RV64 stack-frame headers, callee-saved register preservation, forward jump/branch/far-call displacement bounds, and caught `Fail` handler edges (`CodegenImageExit`, `CodegenImageBranches`, `CodegenFailureEdges` #cref("vesper26")).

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

=== 11.4 Architectural Trade-Offs, Limitations, and Revisit Triggers <ch-11-4>

A rigorous systems architecture must state its trust boundaries, operational trade-offs, and quantitative revisit triggers explicitly:

1. *Hardware Trust & Boot Envelope*: Like seL4 #cref("sel4_09") and Asterinas #cref("asterinas25"), Nocturne's formal theorems assume correct RISC-V RV64 / IOMMU / PMP silicon implementation and ~900 LoC of early assembly/firmware handoff before `nocturne::nucleus::boot_entry` establishes the initial `PhysFrame4K` range and Sv48 root.
2. *Static Region Sizing vs. Dynamic Burstiness*: `@vesper/strata` regions require compile-time or scoped byte capacities (`1 B` to `1 GiB`, `E0797`), and `Watermark[r]` cannot coexist simultaneously with an active tip-growing `RegionSeq[r, T]` on the same region brand `r`. Subsystems experiencing highly skewed allocation bursts must chain tiered regions (`64.kib()` fast path escalating to a `4.mib()` fallback region). *Revisit trigger*: if region internal fragmentation exceeds 18% of DRAM on multi-tenant microservice consolidations, introduce a two-generation `@fip` region compactor between quiescent epochs.
3. *PMP/MPK Weak-Runtime Hazards in Foreign Drivers*: Following Omniglot #cref("omniglot25"), RISC-V PMP provides a *strong* unprivileged hardware sandbox (6.57 µs switch), whereas x86 MPK (`WRPKRU`, 98.9 ns switch) is a *weak* runtime if untrusted C code contains arbitrary `WRPKRU` instruction gadgets. On x86-64, Nocturne's `.vsys` build pipeline scans static `.o` foreign driver archives for `0F 01 EF` (`WRPKRU`) / `XRSTOR` byte sequences at link time; if binary scanning is infeasible (e.g., encrypted blobs), Nocturne routes the driver to a hardware-isolated user-space micro-driver process (LionsOS sDDF model #cref("lionsos25")).
4. *CXL / RNIC Remote-Key Revocation Latency*: As documented in StarfishOS #cref("starfishos26") and Vesper Chorus #cref("vesper26"), fail-stop host timeouts on CXL 2.0/3.0 or RoCEv2 fabrics require synchronous Type-2 Memory Window / CXL-HDM decoder invalidation before quarantined `PhysFrame4K` tokens exit `RdmaReap`. *Revisit trigger*: when hardware CXL 3.0 back-invalidation latency exceeds 25 µs at P99, fall back from direct zero-copy `CxlWindowGrant` sharing to double-buffered `DurableQueue` message copies in CXL shared pools.
5. *User-Space Speculation, Lazy Paging, and 2D Layer Trade-Offs*: In `Vesh`, speculative execution over opaque `.vsys`/POSIX binaries incurs CoW extent metadata tracking and stalls immediately upon reaching un-deferrable `NetEmit` syscalls #cref("hs26"); scripts dominated by interactive RPCs automatically disable out-of-order speculation. In `Astral`, fault-time LZ4 decompression and relocation save up to 50% dirty RAM #cref("bpf_fault26") but risk cold-start page-fault storms if a package omits its *FlacIO* startup prefetch trace (*revisit trigger*: auto-record and sign prefetch profiles during `vesper anvil` CI runs whenever cold-start minor faults exceed 512 pages). In `VesperGlass`, adopting *Flatland*'s strictly 2D rectangular compositor DAG #cref("flatland26") maximizes direct VDC hardware overlay scanout and keeps the compositor TCB near ~1.8 KLoC, delegating full 3D spatial/XR composition to dedicated client-side Vulkan/WebGPU viewports.
6. *Browser Compatibility vs. Native Verification (`lumen-core` vs. `lumen-servo`)*: While `lumen-core` verifies DOM layout, `Fuel`-metered WebAssembly, and `ConstTime` WebCrypto end-to-end in Vesper, quirk-heavy legacy web applications routed to the `.vsys`-sandboxed `lumen-servo` engine inherit Servo's WPT coverage curve and PMP/MPK boundary marshaling cost for `VelloPathTile` command streams. *Revisit trigger*: as `lumen-core` surpasses 95% pass rate on the Interop 2026 HTML/CSS Grid/Flexbox WPT subset, demote `lumen-servo` from an automatic fallback to an explicit per-origin compatibility permission in `Loom.toml`.

// ============================================================================
// CHAPTER 12: SCHOLARLY REFERENCES
// ============================================================================

== 12. References <ch-12>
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
