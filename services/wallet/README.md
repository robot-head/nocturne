# Vesh directory grants

The [Vesper policy](src/lib.ves) checks that the requested grant is
contained in both the parent wallet and the command ceiling, and covers
the command's required operations. Service-only children receive no
directory identity. Granting a directory requires a volume ID and a
non-root directory ID. The host adapter maps Oxbow inode 1, the root,
to ID zero. Permissions for lookup, read, create, truncate and unlink
are independent. Lookup is mandatory for the other directory rights.

The [host adapter](../../scripts/wallet.py) holds an exclusive Oxbow
mount. Each projected path starts at the explicitly donated directory.
No path can select a host file. The mount lock protects inode
revalidation and the operation as one unit. A typed glob produces
`GrantedEntry` records with read-only access bound to the matched
inode. Leading hyphens, spaces and wildcards in the names stay data.
Renaming a new file into the original slot does not transfer the grant.

Run `sh scripts/test-wallet.sh` to exercise the host binding, all 4096
pairs of the six low authority bits, and the allocation-free Vesper
policy in the evaluator, JIT and native executable. The Python adapter
is trusted host code. It does not sandbox arbitrary Python extensions.

## Reducing a live grant

`bin/vesh --admin --sys -c 'cap [@admin=wallet] --rights=64; ps-cap [@sys=supervisor]'`
retains only the task view. Each bit is defined by the Vesper wallet
and its host [Right](../../scripts/wallet.py) counterpart. A directory
mask must retain lookup. The shell narrows its prompt and all previously
bound directories, even if a later operation fails. It invalidates any
plans checked with the old wallet. A grant reduction stands alone and
requires settled jobs and layers. Nothing can restore dropped rights
within that shell. The direct Prism form reports the reduced wallet
for the lifetime of its process. Its output contains no usable handle.
