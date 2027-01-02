# Keystone

Launch the [Astral demo](../astral/) first to create the example ledger
and keyring. Then run from the repository root.

~~~sh
bin/vesperglass --app keystone --store demo/store --vault demo/keys
~~~

The grants are independent. The hosted view is read only. Use **Tab**
or the left and right arrows to move among system and graft profiles.
**R** refreshes the selected profile. Scroll the capability list to
review additions, removals and retained grants.

The two cards describe the selected and previous generations of one
Astral profile. Each shows the signed root and publisher ID, abbreviated
to fit. Counts and capabilities cover pinned dependencies. Inspection
checks the signed metadata and runs the Vesper graph validator. It does
not authorize a switch. Activation still runs the Lean cross-check and
the required admission gates. Only fresh admission evidence for that
same head and epoch can light the replay indicator. A Logos42 root count
requires live external coverage. Reopening a store discards that evidence.

With Keystone focused, press **F12** to see the vault's public IDs. Use
**Up** and **Down** to page through the list. **Esc** hides it. The host
compositor draws this overlay separately from the cached window. Focus
changes and withdrawal of the key grant clear the projection. Duplicate
public IDs collapse to one row. A match on the full ID identifies the
selected publisher. It does not demonstrate possession of a private key.

The NVLT provider reads the explicitly granted directory in a separate
process. It returns only 32-byte public fingerprints, without labels.
The inventory accepts up to 64 named keys among at most 1,024 entries.
The constant-time claim applies to the seat's one-word comparison.
Provider I/O, UI rendering and the host are outside that claim. This
view cannot sign, decrypt, enroll passkeys or change the boot profile.
Use a disposable keyring for development. NVLT's local test keys are
owner-only files and lack hardware protection or encryption at rest.
