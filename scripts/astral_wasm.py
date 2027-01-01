"""Closed Wasm packages. The only executable input is a locked core module."""
import json
from types import MappingProxyType

from astral_manifest import check, fields, load, name, read_document, version
from castore import Archive, encode
from castore_hash import digest
from wasm_integer import MAX_BYTES, decode
from wasm_native import Task, prepare_all
from wasm_plan import Limits, plan


def build(binary, label, release="0.1.0", *, export="main", args=(), limits=Limits()):
    name(label)
    version(release)
    check(type(binary) is bytes and len(binary) <= MAX_BYTES)
    decode(plan(binary, limits), export, args)
    check(export.isascii() and export.isprintable() and len(export) > 0)
    metadata = f"""[package]
name = "{label}"
version = "{release}"
edition = "2026"
capability_ceiling = []

[astral]
kind = "wasm"
entry = "guest.wasm"
startup = [0]
"""
    lock = f"""format = 1

[files]
"guest.wasm" = "{digest(binary).hex()}"
"""
    launch = f"""format = 1
export = {json.dumps(export)}
args = {json.dumps(args)}
pages = {limits.pages}
slots = {limits.slots}
fuel = {limits.fuel}
"""
    archive = Archive(encode(((b"Loom.toml", 1, metadata.encode()),
                              (b"Loom.lock", 1, lock.encode()),
                              (b"guest.toml", 1, launch.encode()),
                              (b"guest.wasm", 1, binary))))
    load(archive).verify_files(archive)
    return archive


def request(tree, item, arch, checkpoint):
    check(item.kind == "wasm" and item.root == tree.index.root and item.entry.endswith(b".wasm"))
    check(not item.identity.cbom and not item.edges and not item.stubs,
          "Wasm packages must have an empty capability ceiling and no dependencies")
    check(tree.index.entries[item.entry].size <= MAX_BYTES and set(item.files) == {item.entry})
    # Optional parameters are signed data, never a build recipe or host command.
    args, export, limits = (), "main", Limits()
    if b"guest.toml" in tree.index.entries:
        meta = read_document(tree, b"guest.toml")
        fields(meta, ("format", "export", "args", "pages", "slots", "fuel"))
        check(type(meta["format"]) is int and meta["format"] == 1)
        export = meta["export"]
        check(type(export) is str and export.isascii() and export.isprintable() and 0 < len(export) <= 128)
        check(type(meta["args"]) is list and len(meta["args"]) <= 12)
        args = tuple(meta["args"])
        check(all(type(x) is int for x in args))
        limits = Limits(meta["pages"], meta["slots"], meta["fuel"])
    binary = tree.read(item.entry, checkpoint=checkpoint, limit=MAX_BYTES)
    check(digest(binary) == item.files[item.entry])
    return Task(binary, export, args, arch, limits)


def prepare(tasks, checkpoint):
    if not tasks:
        return MappingProxyType({})
    checkpoint()
    images = prepare_all(tuple(tasks.values()))
    checkpoint()
    return MappingProxyType(dict(zip(tasks, images, strict=True)))


def describe(root, ready):
    build, receipt = ready.build, ready.receipt
    return dict(root=root.hex(), arch=build.arch, module=build.module.digest, binding=receipt.binding,
                kernel=receipt.evidence.closure.kernel, checked=receipt.evidence.closure.checked,
                controls=receipt.evidence.closure.controls)


def launch(store, *, checkpoint=lambda: None):
    """The durable ledger never restores authority from a serialized verdict."""
    from astral_pager import Pager
    with store._lock:
        item = store.package("current").manifest
        check(item.kind == "wasm")
        current = store.profiles["system"]
        prior, evidence = store._admissions.get("system", (None, None))
        if prior != current or not evidence or item.root not in evidence.guests:
            store.activate(current.current, expected=current.epoch, checkpoint=checkpoint)
            current, evidence = store._admissions["system"]
        ready = evidence.guests[item.root]
        check(ready.build.arch == store.arch)
        with Pager(store, current.current) as pages:
            check(pages.file.size == len(ready.build.module.data))
            data = pages.read(0, pages.file.size, checkpoint=checkpoint)
            check(data == ready.build.module.data)
        checkpoint()
        check(store.profiles["system"] == current)
        return ready.execute()
