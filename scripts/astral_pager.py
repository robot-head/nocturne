"""Fault-driven reads of immutable Oxbow extents into private address spaces."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
import itertools
import struct
import subprocess
from threading import RLock
from time import monotonic_ns

from astral_fault import ARCH, frame
from astral_manifest import check
from castore import PAGE, canonical

import local_library
import local_program


@lru_cache(maxsize=1)
def engine():
    return local_library.load("astral/pager", "pager", {
        "choose": ("u64", "u64", "u64", "u64"),
        "install": ("u64", "u64", "words", "bytes"),
    }, ("nucleus", "engines", "grafts", "astral"))


@lru_cache(maxsize=1)
def worker():
    return local_program.build("astral/copier")


# A non-reused software IOMMU domain and increasing queue epochs per mapping.
_domains = itertools.count(1)
REQUEST = struct.Struct("<QQQ")
ROW = struct.Struct("<QQQ")


@dataclass(frozen=True)
class Mapping:
    address: int
    pfn: int
    rights: int
    pte: int
    page: bytes


class Pager:
    """One pinned file. No dictionary or mapping survives the address space."""

    def __init__(self, store, target="current", *, path=None, base=0x400000, fuel=2,
                 tenant=None, cache_slots=64):
        self.store = store
        self.package = store.package(target)
        item = self.package.manifest
        self.path = item.entry if path is None else canonical(path)
        self.file = self.package.tree.index.entries.get(self.path)
        if not self.file or self.file.directory or not self.file.size:
            raise FileNotFoundError("no file to map")
        self.arch = store.arch
        limit = 1 << (38 if self.arch == "rv64" else 47)
        check(type(base) is int and base % PAGE == 0 and PAGE <= base <= limit-self.file.size)
        check(type(fuel) is int and 0 <= fuel < 1 << 64)
        check(type(cache_slots) is int and 0 <= cache_slots <= 256)
        self.tenant, self._cache_slots, self._fuel = tenant, cache_slots, fuel
        self._trial, self._latency, self._hits = None, None, 0
        self.base, self.domain = base, next(_domains)
        self._epoch = 0
        self._records = self.package.header.records
        self._pages, self._blocks, self._packed = {}, {}, {}
        self._lock = RLock()
        self._pending = None
        self._closed = False
        self.batches = self.transferred = self.collectives = 0
        startup = item.startup if self.path == item.entry else ()
        mode = engine().call("choose", self.domain, self.package.number, len(startup), fuel)
        check(mode in (1, 2))
        if tenant and startup:
            decision = tenant.choose_live("FaultPolicy", 3, 0, 1, fuel=fuel)
            if decision:
                mode = decision.index+1
            if mode == 2:
                self._trial = tenant.trial(fuel)
                if self._trial:
                    mode = self._trial.index+1
        self._predicted = startup if mode == 2 else ()
        self._hints = {self._key(i): i for i in self._predicted}
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="oxbow-fault")

    def _copy(self, raw):
        result = bytearray()
        for offset in range(0, len(raw), 8*PAGE):
            block = raw[offset:offset+8*PAGE]
            self._epoch += 1
            request = REQUEST.pack(self.domain, self._epoch, len(block))
            output = subprocess.run([worker()], input=request+block, capture_output=True, timeout=30)
            check(output.returncode == 0 and len(output.stdout) == len(block), "Copier did not drain")
            self.batches += 1
            self.transferred += len(block)//PAGE
            result.extend(output.stdout)
        return bytes(result)

    def _key(self, index):
        if self._closed:
            raise ValueError("closed address space")
        if type(index) is not int or not 0 <= index < len(self.file.leaves):
            raise IndexError("page outside mapping")
        return self._records[self.file.leaves[index]]

    def begin(self, index):
        """Start the collective. Completion alone gives no access to a frame."""
        with self._lock:
            key = self._key(index)
            if index in self._pages or key in self._packed or self._pending is not None:
                return
            keys = [key, *(self._key(i) for i in self._predicted)]
            self._predicted = ()
            self._pending = self._pool.submit(self.store.shards.collect, keys, transfer=self._copy)
            self.collectives += 1

    def _publish(self, index, page, va, rights):
        block = va >> 16
        pfn = index+1
        rows = self._blocks.get(block, b"")+ROW.pack(va, pfn, rights)
        pte = engine().call("install", self.domain, ARCH[self.arch], rows, page)
        check(pte, "page permissions or translation refused")
        mapping = Mapping(va, pfn, rights, pte, page)
        self._blocks[block] = rows
        self._pages[index] = mapping
        return mapping

    def _decode(self, index, record):
        data = frame(record, self.file.leaves[index], self.arch, self.base, self.file.size, index*PAGE)
        return data, self.base+index*PAGE, 1

    def _trim(self, index, required):
        # Grafts see two indices. Private buffers and the already-mapped
        # page table stay in this pager, including during a policy switch.
        while len(self._packed) > self._cache_slots+1:
            candidates = [k for k in self._packed if k != required]
            victim = candidates[0]
            if self.tenant and len(candidates) > 1:
                far = max(candidates, key=lambda k: abs(self._hints.get(k, index)-index))
                action = self.tenant.choose_live("CacheEvict", 3, 0, 1, fuel=self._fuel)
                if action is not None and action.index == 1:
                    victim = far
            del self._packed[victim]

    def fault(self, index, checkpoint=lambda: None):
        with self._lock:
            key = self._key(index)
            checkpoint()
            if index in self._pages:
                return self._pages[index]
            start = monotonic_ns()
            hit = key in self._packed
            while key not in self._packed:
                self.begin(index)
                request = self._pending
                try:
                    self._packed.update(request.result())
                finally:
                    self._pending = None
                checkpoint()
            page, va, rights = self._decode(index, self._packed[key])
            checkpoint()
            self._trim(index, key)
            mapped = self._publish(index, page, va, rights)
            del self._packed[key]
            self._hits += int(hit)
            self._latency = max(self._latency or 0, (monotonic_ns()-start)//1000)
            return mapped

    def read(self, start, length, *, checkpoint=lambda: None):
        with self._lock:
            check(not self._closed and type(start) is int and type(length) is int)
            check(0 <= start <= self.file.size and 0 <= length <= self.file.size-start)
            result = bytearray()
            while len(result) < length:
                i, skip = divmod(start+len(result), PAGE)
                data = self.fault(i, checkpoint).page
                result.extend(data[skip:skip+length-len(result)])
            return bytes(result)

    @property
    def resident(self):
        return len(self._pages)*PAGE

    def close(self):
        with self._lock:
            self._closed = True
            self._pool.shutdown(wait=True, cancel_futures=True)
            self._pending = None
            self._packed.clear()
            self._blocks.clear()
            self._pages.clear()
            if self._trial is not None:
                ticket, self._trial = self._trial, None
                self.tenant.finish(ticket, self._hits, self._latency)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class PolicyPager(Pager):
    """A lease on one freshly checked policy generation, pinned until close."""

    def __init__(self, store, slot):
        from policy_image import BASE, START
        with store._lock:
            policy = store.policy_for(slot)
            if policy is None:
                raise FileNotFoundError("no active policy")
            super().__init__(store, policy.root, base=BASE)
            self.entry = BASE+START
            self._image = policy.image

    def _decode(self, index, record):
        page, va, _ = super()._decode(index, record)
        offset = index*PAGE
        check(page == self._image[offset:offset+PAGE].ljust(PAGE, b"\0"),
              "page differs from the sealed RX segment")
        return page, va, 5
