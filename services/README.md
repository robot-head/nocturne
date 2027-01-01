# Strata services

The namespace stores up to 32 bindings. The directory server interns name
components by exact bytes. IDs 0 and 1 are reserved. A walk starts at a
binding already authorized by the caller and accepts up to 16 components.
Every directory on the descent must permit search. Mount crossing requires
an explicit flag. A stale namespace epoch invalidates the request. Metadata
carries no authority to open or modify a file.

`@nocturne/strata` uses a 64 KiB lexical scratch region and a caller's
longer-lived region. A successful lookup copies one dentry, commits the
destination watermark and charges one entry to the cache. Scratch is
rewound on both paths. Callers must reserve enough space in the destination
for their entry budget. There is no general allocator in these packages.

Run `sh scripts/test-services.sh`. Both packages have typed lint checks.
The generic promotion test runs as a native executable because the package
evaluator declines the cross-region generic. The rejection cases check
region identity and use after rewind.
