# Boot ABI snapshots

These are the native export manifests from Vesper for Nocturne 0.1.0.
The RV64 board uses `rv64.json`. The Arm and x86 adapters expose the
same `board.json`. The user shell uses `bootsh.json` on all three.
These declarations contain the call shapes and the full set of foreign
symbols. The board link and ELF checks separately validate each target.

Run `sh scripts/test-console.sh` with Vesper and its `vesper-semver`
companion. The test compares all six fresh interfaces before booting
and asks the companion to reject an altered call signature, foreign
authority and symbol set. Each baseline must match the candidate's
decoded JSON exactly. A compatible addition still requires review of
the linked assembly and the capability boundary. There is no automatic
baseline refresh. A deliberate change should be accompanied by the
updated manifest, matching stubs and new compatibility tests.
