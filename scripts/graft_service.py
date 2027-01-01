"""Tenant-local policy leases mounted through a distinct GraftAdmin grant."""
from dataclasses import dataclass
from functools import lru_cache
import itertools
import struct
from threading import RLock

from astral_manifest import SLOTS, check, load
import local_library
from vpkg import Vpkg

SLOT = {"SchedPolicy": 0, "CacheEvict": 1, "FaultPolicy": 2, "Polymorph": 3}
domains = itertools.count(1)


@lru_cache(maxsize=1)
def bridge():
    return local_library.load("grafts/dispatch", "dispatch", {
        "choose": ("u64", "words", "words"), "train": ("u64", "words")
    }, ("grafts", "grafts/tuner"))


def words(*values):
    check(all(type(n) is int and 0 <= n < 1 << 64 for n in values))
    return struct.pack(f"<{len(values)}Q", *values)


@dataclass(frozen=True)
class Decision:
    domain: int
    epoch: int
    slot: str
    index: int
    fallback: bool
    error: int


def select(slot, lease, offer):
    result = bridge().call("choose", SLOT[slot], words(*lease), words(*offer))
    if not result:
        raise ValueError("empty or invalid offer")
    return Decision(offer[0], offer[1], slot, (result & 255)-1, bool(result & 256), result >> 16)


class Tenant:
    def __init__(self, store):
        self.store = store
        self.domain = next(domains)
        self._lock = RLock()
        self._pending = None
        self._history = []
        self._trained = 0

    def install(self, slot, packet, checkpoint=lambda: None):
        """The input grant authorizes a single graft, never a system switch."""
        check(slot in SLOTS)
        # Pin the input before admission even if a caller supplied a mutable view.
        data = bytes(packet)
        package = Vpkg(data, self.store.trust)
        item = load(package.tree, policy=self.store.policy & package.header.publisher.ceiling)
        check(item.slot == slot and item.kind == "graft" and item.arch == self.store.arch)
        with self._lock:
            epoch = self.store.profiles[slot].epoch
            staged, _ = self.store.stage(data, checkpoint=checkpoint)
            check(staged.manifest.root == item.root)
            result = self.store.activate(staged.number, slot=slot, expected=epoch, checkpoint=checkpoint)
            if slot == "Polymorph":
                self._history.clear()
                self._trained = result["epoch"]
                self._pending = None
            return result

    def live(self):
        """Only return current, locally attested slots in this session."""
        with self._lock, self.store._lock:
            active = {}
            for slot in SLOT:
                try:
                    policy = self.store.policy_for(slot)
                except PermissionError:
                    continue
                if policy is not None:
                    active[slot] = self.store.profiles[slot].epoch
            return active

    def choose_live(self, slot, eligible, baseline, ranked, *, fuel=2):
        check(slot in SLOTS)
        with self._lock, self.store._lock:
            if slot not in self.live():
                return None
            return self.choose(slot, eligible, baseline, ranked, fuel=fuel)

    def choose(self, slot, eligible, baseline, ranked, *, fuel=2):
        """Keep the slot's generation stable through the lexical decision."""
        check(slot in SLOTS)
        with self._lock, self.store._lock:
            active = self.store.policy_for(slot)
            if active is None:
                raise PermissionError("no active policy")
            epoch = self.store.profiles[slot].epoch
            preference = active.preference
            if slot == "Polymorph" and preference:
                check((eligible, baseline, ranked) == (3, 0, 1))
                if epoch != self._trained:
                    self._history.clear()
                    self._pending = None
                    self._trained = epoch
                check(self._pending is None, "observation still outstanding")
                recommendation = bridge().call("train", self.domain, words(*self._history))
                check(recommendation in (1, 2))
                preference = recommendation-1
            lease = (self.domain, epoch, preference, fuel)
            result = select(slot, lease, (self.domain, epoch, eligible, baseline, ranked))
            if slot == "Polymorph" and active.preference and not result.fallback:
                self._pending = result
            return result

    def trial(self, fuel):
        """Reserve at most one measured prefetch window per controller."""
        with self._lock:
            if self._pending is not None:
                return None
            return self.choose_live("Polymorph", 3, 0, 1, fuel=fuel)

    def finish(self, decision, hits, tail_us):
        with self._lock, self.store._lock:
            if decision is None or self._pending is not decision:
                return
            if decision.epoch != self.store.profiles["Polymorph"].epoch or tail_us is None:
                self._pending = None
                return
            self.observe(decision, min(0xffffffff, hits), min(0xffffffff, tail_us))

    def observe(self, decision, hits, tail_us):
        with self._lock, self.store._lock:
            check(self._pending is not None and decision is self._pending)
            check(decision.epoch == self.store.profiles["Polymorph"].epoch)
            check(type(hits) is int and type(tail_us) is int)
            check(0 <= hits < 1 << 32 and 0 <= tail_us < 1 << 32)
            self._history.extend((decision.index, hits, tail_us))
            if len(self._history) == 192:
                self._history.clear()
            self._pending = None
