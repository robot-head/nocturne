"""OCI image-layout 1.0.0 to signed, host-inert Astral sysroot data."""
from functools import lru_cache
import hashlib
import json
import os
import re
import stat
import struct

from aegis_unpack import ENCODINGS, MAX_BLOB, MAX_LAYER, Unpacker
from astral_cli import subdirectory
from astral_manifest import check
from castore import Archive, canonical, encode
from crucible import sysroot
import local_library

ARCH = {"amd64": "x86_64", "arm64": "aarch64", "riscv64": "rv64"}
GPU_ARCH = {1: "x86_64", 2: "aarch64"}
BASE = "application/vnd.oci.image."
MANIFEST, CONFIG = BASE+"manifest.v1+json", BASE+"config.v1+json"
TAG = "org.opencontainers.image.ref.name"
BOM = struct.Struct("<16sIIBBH")
META = 2 << 20
FORMAT = "nocturne.aegis/1"
ANNO = "org.nocturne.aegis."


@lru_cache(maxsize=1)
def engine():
    return local_library.load("aegis", "aegis", {
        "admit": ("bytes", "bytes")+("u64",)*5, "mode": ("u64", "u64"),
    })


def text(value):
    check(type(value) is str and "\0" not in value and len(value.encode()) <= 4095)
    return value


def vector(values):
    check(type(values) is list and len(values) <= 1024)
    return [text(value) for value in values]


def default(config, field, fallback):
    value = config.get(field)
    return fallback if value is None else value


def mapping(obj):
    check(type(obj) is dict)
    return obj


def document(data):
    def unique(items):
        result = dict(items)
        check(len(items) == len(result), "duplicate JSON field")
        return result
    try:
        return mapping(json.loads(data.decode("utf-8"), object_pairs_hook=unique,
                                  parse_constant=lambda _: check(False)))
    except RecursionError:
        raise ValueError("JSON nesting limit exceeded") from None


def dump(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def local(fd, name, limit):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=fd), "rb") as f:
        st = os.fstat(f.fileno())
        check(stat.S_ISREG(st.st_mode) and 0 < st.st_size <= limit)
        data = f.read(limit+1)
        check(st.st_size == len(data))
        return data


def sha(value):
    check(type(value) is str and re.fullmatch("sha256:[0-9a-f]{64}", value))
    return bytes.fromhex(value[7:])


def blob(fd, row, media, limit):
    check(mapping(row).get("mediaType") in media and not row.get("urls") and "data" not in row)
    size = row.get("size")
    check(type(size) is int and 0 < size <= limit)
    digest = sha(row.get("digest"))
    raw = local(fd, digest.hex(), size)
    check(len(raw) == size and hashlib.sha256(raw).digest() == digest, "OCI digest does not match")
    return raw


def select(index, arch, ref):
    choices = index.get("manifests")
    check(index.get("schemaVersion") == 2 and type(choices) is list and 1 <= len(choices) <= 512)
    selected = []
    for item in choices:
        platform = mapping(mapping(item).get("platform", {}))
        if platform and (platform.get("os") != "linux" or ARCH.get(text(platform.get("architecture"))) != arch):
            continue
        annotation = mapping(item.get("annotations", {}))
        if ref is None or ref in (annotation.get(TAG), item.get("digest")):
            selected.append(item)
    check(len(selected) == 1, "select exactly one matching OCI manifest")
    return selected[0]


def numeric(annotations, field, default):
    value = annotations.get(ANNO+field, str(default))
    check(type(value) is str and re.fullmatch(r"[0-9]{1,8}", value))
    return int(value)


def process(config):
    entry = vector(default(config, "Entrypoint", []))
    cmd = vector(default(config, "Cmd", []))
    env = vector(default(config, "Env", []))
    check(len(entry)+len(cmd) <= 1024)
    check(all(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*=.*", e, re.DOTALL) for e in env))
    names = [e.partition("=")[0] for e in env]
    check(len(set(names)) == len(names))
    workdir = text(default(config, "WorkingDir", "")) or "/"
    check(workdir.startswith("/"))
    if workdir != "/":
        canonical(workdir[1:].rstrip("/"))
    user = text(default(config, "User", "")) or "0"
    check(re.fullmatch(r"[A-Za-z0-9_.-]{1,64}(:[A-Za-z0-9_.-]{1,64})?", user))
    ports = sorted(mapping(default(config, "ExposedPorts", {})))
    check(len(ports) <= 256)
    for label in ports:
        check(re.fullmatch(r"[0-9]{1,5}(/(tcp|udp|sctp))?", label) and
              1 <= int(label.partition("/")[0]) <= 65535 and config["ExposedPorts"][label] == {})
    return dict(Entrypoint=entry, Cmd=cmd, Env=env, WorkingDir=workdir, User=user,
                ExposedPorts={key: {} for key in ports})


def project(files, arch, manifest, config, annotations, label, release):
    check(files)
    rows, items = [], [(b"files", 13, b"")]
    for key, item in sorted(files.items()):
        mode = engine().call("mode", item.kind, item.mode)
        check(mode)
        rows.append([key.decode(), mode, item.uid, item.gid])
        items.append((b"files/"+key, 13 if item.kind == 1 else 1, item.data))
    metadata = dump(rows)
    check(len(metadata) <= 8 << 20)
    items.append((b"metadata", 1, metadata))
    root = Archive(encode(items)).index.root
    mib = numeric(annotations, "region-mib", 256)
    fuel = numeric(annotations, "fuel", 1 << 20)
    tier = numeric(annotations, "tier", 1)
    gpu = numeric(annotations, "gpu", 0)
    check(not gpu or (tier == 2 and GPU_ARCH.get(gpu) == arch), "invalid OCI GPU request")
    check(1 <= tier <= 2 and not any(key.startswith(ANNO) and
          key not in {ANNO+n for n in ("region-mib", "fuel", "tier", "gpu")} for key in annotations))
    cbom = BOM.pack(root[:16], mib, fuel, tier, gpu, 0)
    check(engine().call("admit", cbom, root, 4096, 1 << 24, 3, gpu, 0) == tier)
    doc = dump(dict(format=FORMAT, root=root.hex(), arch=arch, manifest=manifest,
                    process=process(config)))
    check(len(doc) <= META)
    nodes = [(b"oci.json", 1, doc), (b"oci.cbom", 1, cbom), (b"rootfs", 13, b"")]
    nodes.extend((b"rootfs/"+k, mode, data) for k, mode, data in items)
    archive = sysroot(label, release, "oci.json", nodes)
    check(archive.index.nodes[b"rootfs"] == root)
    return archive


def build(directory, arch, ref, label, release, guest):
    check(arch in ARCH.values())
    with subdirectory(directory) as layout, subdirectory("blobs", layout) as blobs, \
            subdirectory("sha256", blobs) as repo:
        check(document(local(layout, "oci-layout", 4096)).get("imageLayoutVersion") == "1.0.0")
        descriptor = select(document(local(layout, "index.json", META)), arch, ref)
        manifest = document(blob(repo, descriptor, (MANIFEST,), META))
        check(manifest.get("schemaVersion") == 2 and manifest.get("mediaType", MANIFEST) == MANIFEST)
        config = document(blob(repo, manifest.get("config"), (CONFIG,), META))
        check(config.get("os") == "linux" and ARCH.get(text(config.get("architecture"))) == arch)
        check(mapping(config.get("rootfs")).get("type") == "layers")
        ids = config["rootfs"].get("diff_ids")
        layers = manifest.get("layers")
        check(type(layers) is list and type(ids) is list and 0 < len(ids) == len(layers) <= 128)
        remaining, tree = 2*MAX_LAYER, {}
        for desc, diff in zip(layers, ids, strict=True):
            data = blob(repo, desc, tuple(ENCODINGS), MAX_BLOB)
            tree, expanded = guest.apply(tree, desc["mediaType"], data, sha(diff), remaining)
            remaining -= expanded
        return project(tree, arch, descriptor["digest"], mapping(default(config, "config", {})),
                       mapping(manifest.get("annotations", {})), label, release)


def imported(args):
    with Unpacker() as guest:
        return build(args.layout, args.arch, args.ref, args.name, args.release, guest)
