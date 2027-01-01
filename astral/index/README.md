# Castore wire v1

All integers use unsigned little-endian encoding. The first 64 bytes
are the Vesper `CastoreMerkleWire`. The header contains `NCA1`, revision
1, page shift 12, two reserved zero bytes, u32 entry and unique leaf
counts, u64 expanded and index lengths, and the 32-byte root. The index
length excludes the header. A separate trusted root pins the tree. An
archive alone only establishes internal consistency.

Each index row holds u16 path length, u16 Oxbow mode, u32 leaf count,
u64 file length, the path, and the ordered 32-byte leaf IDs. The high bit
of the mode nibble denotes a directory. The other bits grant read, write
and execute in increasing order of significance. Directories have zero
length. Names are nonempty relative NFC UTF-8, ordered strictly by bytes.
Parents appear explicitly before children. There are no links, special
files, owner IDs, traversal segments or host path expansions.

For domain byte `t` and payload `x`, a node ID is BLAKE3 over
`Nocturne/Castore/v1\0 || t || u64(len(x)) || x`.

* A `B` payload is a logical block of 1 to 4096 uncompressed bytes.
* An `F` payload is u64 file length followed by the ordered leaf IDs.
* A `D` payload starts with the u32 child count. Each child contributes
  u16 basename length, u8 mode, basename bytes and its node ID. Children
  are ordered by basename. The root is the implicit top directory.

The body holds one record per distinct block in ascending ID order.
Each has u16 expanded length, u16 compressed length and the block. A zero
compressed length indicates literal data. Otherwise the payload is one
independent raw LZ4 block strictly smaller than its expanded length.
The representation uses EROFS-style page compression and is a distinct
wire format with its own reader.

The native scan bounds the index at 128 MiB, entries at 65535, expanded
bytes at 4 GiB, and unique leaves at 1048576. Index construction verifies
the directory tree, every file hash, the distinct lengths and the pinned
root. Page verification decompresses into a private destination and checks
the full leaf ID before releasing any bytes. Opening an archive visits
record headers only. Reading one file expands only its referenced pages.
