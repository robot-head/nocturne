"""File stages executed at the Oxbow service boundary with projected grants."""
from functools import lru_cache
import os
import struct

import local_library
from oxbow import BLOCK, DIR
from prism_schema import Value
from semisolate import Layer
from wallet import RO, Right, relative

ENTRY = struct.Struct("<QQIIII")


@lru_cache(maxsize=1)
def catalogue():
    return local_library.load("prism/files", "entries",
                              {"entries": ("bytes", "u64", "u64", "buffer")})


@lru_cache(maxsize=1)
def eraser():
    return local_library.load("prism/erase", "erase", {"wipe": ("buffer",)})


def _row(item, path, depth):
    return dict(inode=item.inode, size=item.size, mode=item.mode, depth=depth, path=os.fsdecode(path))


def listing(wallet, path=None, *, depth=31):
    """Resolve once, then interpret all returned offsets on that frozen root."""
    if not 1 <= depth <= 31:
        raise ValueError("depth must be in 1..31")
    with wallet._at(path, RO, here=True) as (volume, target):
        start = volume.stat(target)
        prefix = b"" if path is None else relative(path)
        if not start.mode & DIR:
            return [_row(start, prefix, 0)]
        snapshot = volume._current
    output = bytearray(31 * ENTRY.size)
    count = catalogue().call("entries", snapshot.data, start.inode, depth, output)
    if not 0 < count <= 32:
        raise PermissionError("cannot traverse this directory")
    paths = {start.inode: (prefix, 0)}
    rows = []
    for i in range(count-1):
        inode, parent, slot, level, size, mode = ENTRY.unpack_from(output, i*ENTRY.size)
        item = snapshot.entries.get(inode)
        if (item is None or slot >= 31 or parent not in paths or inode in paths or
                (item.parent, item.size, item.mode) != (parent, size, mode) or
                struct.unpack_from("<Q", snapshot.data, (slot+1)*128)[0] != inode):
            raise ValueError("Oxbow descriptor mismatch")
        base, prior = paths[parent]
        if level != prior+1 or level > depth:
            raise ValueError("Oxbow path depth mismatch")
        full = (base+b"/" if base else b"")+item.name
        if item.mode & DIR:
            paths[inode] = full, level
        rows.append(_row(item, full, level))
    return rows


def copy_file(wallet, destination, args, *, move=False):
    src, dst = args["arg_source"], args["arg_target"]
    info = wallet.stat(src)
    if move:
        wallet.move(src, destination, dst)
    else:
        wallet.reflink(src, destination, dst, replace=args.get("replace", False))
    after = destination.stat(dst)
    return [dict(source=info.inode, target=after.inode, size=after.size,
                 shared=0 if move else len(after.pages), path=os.fsdecode(relative(dst)))]


def clear(data):
    page = bytearray(BLOCK)
    zeros = bytearray(len(data))
    for i in range(0, len(data), BLOCK):
        # The staging adapter releases a cleared private page. Copies held
        # by earlier immutable roots remain live until their leases expire.
        chunk = data[i:i+BLOCK]
        page[:len(chunk)] = chunk
        if eraser().call("wipe", page) != BLOCK:
            raise OSError("failed staged wipe")
        zeros[i:i+len(chunk)] = page[:len(chunk)]
    return zeros


def remove(wallet, name, *, scrub=False):
    """Use only inside a recoverable layer, including for a single leaf."""
    if not wallet._cwd or not isinstance(wallet._cwd.image, Layer):
        raise PermissionError("removal requires a private epoch")
    with wallet._at(None, Right.UNLINK, here=True):
        if isinstance(name, Value):
            if not name.glob or name.secret:
                raise ValueError("expected a typed glob")
            matches = [(item.name, item.inode) for item in wallet.glob(name.data)]
        else:
            matches = [(relative(name), wallet.stat(name).inode)]
        if not matches:
            raise FileNotFoundError("glob matched no entries")
        changes = []
        for path, inode in matches:
            item = wallet.stat(path)
            if item.inode != inode:
                raise PermissionError("stale file grant")
            if scrub:
                if item.mode & DIR:
                    raise IsADirectoryError("cannot scrub a directory")
                wallet.write(path, clear(wallet.read(path)))
            wallet.remove(path)
            changes.append(dict(inode=inode, size=item.size, path=os.fsdecode(path), undo=0))
        return changes


def undo(wallet, generation):
    """Restore a deletion-only epoch from its immediate validated predecessor.

    The generation identifies an edit on the explicitly mounted volume. It
    conveys no authority. Mint new inode identities for the restored files.
    """
    from wallet import DIRECTORY
    from semisolate import _path
    with wallet._at(None, DIRECTORY, here=True) as (fs, prefix):
        if isinstance(fs, Layer) or generation != fs.generation:
            raise ValueError("stale undo epoch")
        current = fs._current
        previous = next((root for slot, root in fs._roots.items()
                         if slot not in fs._orphans and root.generation == generation-1
                         and fs._core.call("follows", root.data, current.data) == generation), None)
        if not previous or any(previous.entries.get(i) != entry for i, entry in current.entries.items()):
            raise ValueError("the previous edit was not a recoverable removal")
        deleted = previous.entries.keys()-current.entries.keys()
        if not deleted:
            raise ValueError("nothing to restore")
        paths = [(_path(previous, i), previous.entries[i]) for i in deleted]
        if any(not p.startswith(prefix+b"/") for p, _ in paths):
            raise PermissionError("undo crosses a grant boundary")
        # Copy all pages before allocating. The first allocation can reuse
        # a page once its last old checkpoint has been retired.
        restore = []
        for path, item in sorted(paths):
            data = b"".join(fs._page(*ref, cache=False) for ref in item.pages)[:item.size]
            restore.append((path, item.mode, data))
        with Layer(fs) as layer:
            for path, mode, data in restore:
                if mode & DIR:
                    layer.mkdir(path, mode=mode & 7)
                else:
                    layer.write(path, data, mode=mode)
            return layer.commit()
