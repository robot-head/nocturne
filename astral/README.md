# Astral

Run `sh scripts/test-astral.sh` from the repository root.

## ELF admission

[plan](src/lib.ves) checks the capsule subset of little-endian ELF64.
The loader must copy each checked file range into fresh zero-filled pages,
use the virtual addresses in the resulting plan and ignore physical
addresses and section headers. Only executable files with a single RX
extent and up to two following R or RW extents are accepted. The program
headers are contiguous, page-aligned loads. Each extent is at most 64 MiB.
No interpreter or automatic fixups are allowed in this profile.

[acceptable](src/image.ves) applies to the final executable bytes, including
any earlier relocations. The flag `shared` adds a landing-instruction
requirement. It does not attest to branch-target integrity. Enabling a
shared domain also requires enforced control flow, no aliases or adjacent
executable pages from other sources, immutable code and trusted trap paths.
Use a separate address space if those conditions cannot be established.

Arm considers each aligned instruction and uses the encoding of
`msr POR_EL0, Xt` from the architecture, as well as the document's two
reserved encodings. x86 checks the entire byte stream, including unaligned
positions, and conservatively rejects extended-state restore groups.
RISC-V relies on machine-mode PMP and checks halfword alignment.
