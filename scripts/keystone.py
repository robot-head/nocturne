"""Read-only projections of Astral heads and the NVLT public inventory."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import struct
from subprocess import SubprocessError
from time import monotonic

from astral_manifest import caps
from astral_store import HEADS
import local_library
from wallet import Right

STORE, KEY = Right.STORE, Right.KEY


@lru_cache(maxsize=1)
def engine():
    return local_library.load("keystone", "keystone",
                              {"compare": ("u64",)*3+("word_buffer",), "visible": ("u64",)*4},
                              ("vesperglass/seat",))


def compare(prior, current, ceiling):
    result = bytearray(24)
    if not engine().call("compare", prior, current, ceiling, result):
        raise ValueError("Profile outside policy")
    return tuple(caps(mask) for mask in struct.unpack("<3Q", result))


def inspect_head(store, slot, known):
    info = store.timeline(slot, known)
    if info:
        old = (info["previous"] or {}).get("cbom", 0)
        new = (info["current"] or {}).get("cbom", 0)
        added, removed, common = compare(old, new, info["policy"])
        info["delta"] = tuple((op, cap) for op, items in (("+", added), ("−", removed), ("=", common))
                              for cap in items)
    return info


class Deck:
    """The UI sees public metadata, never a package stream or secret material."""
    def __init__(self, runtime):
        self._runtime = runtime
        self.worker = ThreadPoolExecutor(1, thread_name_prefix="keystone")
        self.mask = self.sequence = self.serial = 0
        self.head = self.pending = self.request = self.keys = None
        self.slot = HEADS[0]
        self.next_check = 0
        self.error = self.warning = ""

    def redact(self):
        if self.request is not None:
            self.request.cancel()
        self.serial = 0
        self.keys = self.request = None
        self.warning = ""

    def forget(self):
        self.redact()
        if self.pending is not None:
            self.pending.cancel()
        self.pending = self.head = None
        self.next_check = 0
        self.error = ""
        self.sequence += 1

    def close(self):
        self.forget()
        self.worker.shutdown(wait=True, cancel_futures=True)

    def sync(self):
        mask = self._runtime.wallet.rights & (STORE | KEY)
        if mask != self.mask:
            self.mask = mask
            self.forget()
            return True
        return False

    def reveal(self, focus):
        self.sync()
        self.redact()
        if self.mask & KEY and focus.serial:
            self.serial = focus.serial
            self.request = self.worker.submit(self._runtime.services.vault.identities)

    def authorized(self, current, xray):
        self.sync()
        if not self.serial:
            return False
        if not engine().call("visible", self.serial, current, int(xray), int(bool(self.mask & KEY))):
            self.redact()
            return False
        return True

    def refresh(self, *, wait=False):
        changed = self.sync()
        if self.request is not None and (wait or self.request.done()):
            try:
                self.keys = self.request.result()
            except (OSError, ValueError, SubprocessError):
                self.warning = "Key inventory unavailable"
            self.request = None
            changed = True
        if self.mask & STORE:
            if self.pending is None and monotonic() >= self.next_check:
                known = self.head["stamp"] if self.head else None
                self.pending = self.worker.submit(inspect_head, self._runtime.services.store,
                                                  self.slot, known)
                self.next_check = monotonic()+.5
            if self.pending is not None and (wait or self.pending.done()):
                try:
                    result = self.pending.result()
                    if result is not None:
                        self.head = result
                        self.error = ""
                        changed = True
                except BlockingIOError:
                    # Avoid concurrent refresh while Astral replays a switch.
                    changed |= self.head is not None or self.error != "Store busy"
                    self.head = None
                    self.error = "Store busy"
                except (OSError, ValueError, SubprocessError):
                    changed |= self.head is not None or not self.error
                    self.head = None
                    self.error = "Profile validation failed"
                self.pending = None
        if changed:
            self.sequence += 1
        return self.sync() or changed
