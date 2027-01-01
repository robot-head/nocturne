# Prism archive

Prepare the locked Vesper sources with `sh scripts/vesper-source.sh`. The
pure Vesper codec operates on bounded borrowed slices. The host adapter
binds its page and index operations to the [Castore format](../../astral/index/README.md).

```sh
printf 'hello' | bin/prism archive --name=docs/msg | bin/prism archive --unpack
bin/prism --image pod.oxbow --cwd work archive --tree=project > project.nca
bin/prism --image pod.oxbow --cwd work --write archive --unpack --tree=restored < project.nca
```

An unqualified byte stream packs one file named `data`. A name can have
multiple path segments. Unpacking to stdout requires exactly one file.
Use `--tree` for a directory, including empty subdirectories. Extraction
creates a fresh destination and refuses every collision. The resulting
JSON receipt reports the verified root, entry count and byte count.

Vesh projects read and create grants separately. A pipeline such as
`archive [@cwd=cwd] --tree=src |> archive [@cwd=cwd] --unpack --tree=dst`
reads a frozen Oxbow snapshot and commits once. Stale generations,
insufficient space, bad pages and failed downstream stages discard the
entire write. The root directory is the caller's new container. Names
and modes of children are preserved. Only the Oxbow adapter can touch
a directory. Byte-only stages retain the zero-directory wallet.

The CLI has a 64 MiB byte budget. Oxbow v1 limits one volume to 31
non-root entries, 40-byte names and 32 KiB files. The archive index and
lazy page APIs have independent, larger limits. Run `sh scripts/test-archive.sh`
to exercise the codec, Vesper BLAKE3, mapped reads and transactional CLI.
