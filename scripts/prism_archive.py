"""Adapt non-root Oxbow snapshots to Prism's pure Castore codec."""
from castore import Archive, canonical, encode
from oxbow import DIR, MAX_FILE
from prism_stream import LIMIT, encode as receipt
from semisolate import Layer
from wallet import relative


def contents(directory, prefix=b""):
    for entry in directory.glob():
        name = prefix+entry.name
        if entry.mode & DIR:
            yield name, entry.mode, b""
            yield from contents(directory.subdir(entry.name), name+b"/")
        else:
            yield name, entry.mode, entry.read()


def single(name, raw):
    path = canonical(relative(name))
    for i, ch in enumerate(path):
        if ch == 47:
            yield path[:i], 15, b""
    yield path, 3, raw


def install(wallet, path, tree, checkpoint):
    # Staged edits have no visible effect until the foreground transaction
    # commits. Never open an existing destination, even when it is empty.
    if not isinstance(wallet._cwd.image, Layer):
        raise PermissionError()
    prefix = relative(path)
    entries = tree.index.entries
    if len(entries) > 30 or any(entry.size > MAX_FILE for entry in entries.values()):
        raise ValueError("tree exceeds Oxbow v1 capacity")
    paths = {name: relative(prefix+b"/"+name) for name in entries}
    wallet.mkdir(prefix)
    for name, entry in entries.items():
        checkpoint()
        if entry.directory:
            wallet.mkdir(paths[name])
        else:
            wallet.write(paths[name], tree.read(name, checkpoint=checkpoint), mode=entry.mode)
    for name in reversed(entries):
        entry = entries[name]
        if entry.directory and entry.mode != 15:
            wallet.finish_directory(paths[name], entry.mode & 7)
    return receipt(dict(root=tree.index.root.hex(), entries=len(entries), bytes=tree.index.expanded))


def archive(wallet, args, raw, checkpoint):
    path = args.get("tree")
    if args.get("unpack"):
        tree = Archive(raw)
        if path:
            return install(wallet, path, tree, checkpoint)
        files = [key for key, row in tree.index.entries.items() if not row.directory]
        if len(files) != 1:
            raise ValueError("expected an archive with one file")
        return tree.read(files[0], checkpoint=checkpoint)
    if path:
        with Layer(wallet._cwd.image) as snapshot:
            source = snapshot.delegate(wallet).subdir(path)
            return encode(contents(source), checkpoint=checkpoint, limit=LIMIT)
    if len(raw) > LIMIT:
        raise ValueError("single file exceeds the session budget")
    return encode(single(args.get("name", "data"), raw), checkpoint=checkpoint, limit=LIMIT)
