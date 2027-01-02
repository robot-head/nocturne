"""VesperGlass Constellation Desktop Shell substrate (§10.5).

Implements Meridian overview-detail lens specs, Sculpin direct-manipulation
filter-to-vrel synthesis, StagedFeedforwardPill linear-lifecycle queue,
domain-colored X-Ray halos, MasonTile elastic tiling, the Super+K / Ctrl+K
Omni-Palette, and cross-app ViewHolderCap transclusion cards.
"""
from dataclasses import dataclass, field
from enum import Enum, IntEnum
import hashlib
import hmac
import time


class DetailPlacement(IntEnum):
    INLINE_PEEK = 1
    SPLIT_RIGHT = 2
    SPLIT_BOTTOM = 3
    CANVAS_FOCUS = 4


class OverviewLayout(IntEnum):
    MILLER_COLUMNS = 1
    AOSOA_GRID = 2
    SPATIAL_GRAPH = 3
    VECTOR_PLOT = 4


class DomainKind(Enum):
    NATIVE_VESPER = "native"      # Cyan halo
    AEGIS_LINUX = "aegis"         # Amber halo
    LUMEN_WEB = "lumen"           # Violet halo
    KEYSTONE_SECRET = "keystone"  # Emerald halo


# Compositor-owned trusted F12 X-Ray halo colors (hex RGB).
DOMAIN_HALO = {
    DomainKind.NATIVE_VESPER: "40d7dc",    # Cyan
    DomainKind.AEGIS_LINUX: "f4bb83",      # Amber
    DomainKind.LUMEN_WEB: "b9abfa",        # Violet
    DomainKind.KEYSTONE_SECRET: "91d9ae",  # Emerald
}

DOMAIN_LABEL = {
    DomainKind.NATIVE_VESPER: "Native Vesper",
    DomainKind.AEGIS_LINUX: "Aegis / Crucible-Linux",
    DomainKind.LUMEN_WEB: "Lumen Web Origin",
    DomainKind.KEYSTONE_SECRET: "Keystone Sealed",
}


def domain_halo(app) -> str:
    kind = getattr(app, "domain_kind", DomainKind.NATIVE_VESPER)
    return DOMAIN_HALO.get(kind, DOMAIN_HALO[DomainKind.NATIVE_VESPER])


def domain_tag(app) -> str:
    kind = getattr(app, "domain_kind", DomainKind.NATIVE_VESPER)
    return DOMAIN_LABEL.get(kind, DOMAIN_LABEL[DomainKind.NATIVE_VESPER])


@dataclass(frozen=True, slots=True)
class MeridianLensSpec:
    maru_ia_schema_hash: str
    projected_hot_mask: int
    overview_mode: OverviewLayout
    detail_mode: DetailPlacement


@dataclass(frozen=True, slots=True)
class SculptedFilterOp:
    column_name: str
    column_slot: int
    min_threshold: int = 0
    max_threshold: int | None = None
    contains: str = ""
    sort_descending: bool = False

    def to_vrel(self, source: str = "oxbow.entries") -> str:
        """Synthesize a live, reproducible `|> vrel` pipeline expression (Sculpin)."""
        parts = [source]
        predicates = []
        if self.min_threshold > 0:
            predicates.append(f"{self.column_name} >= {self.min_threshold}")
        if self.max_threshold is not None:
            predicates.append(f"{self.column_name} <= {self.max_threshold}")
        if self.contains:
            safe = self.contains.replace('"', '\\"')
            predicates.append(f'contains({self.column_name}, "{safe}")')
        if predicates:
            parts.append("vrel filter " + " && ".join(predicates))
        direction = "desc" if self.sort_descending else "asc"
        parts.append(f"vrel sort {self.column_name} {direction}")
        return " |> ".join(parts)


@dataclass
class LensView:
    spec: MeridianLensSpec
    filter_op: SculptedFilterOp
    revision: int = 1

    def reshape_without_copy(
        self,
        *,
        overview: OverviewLayout | None = None,
        detail: DetailPlacement | None = None,
        filter_op: SculptedFilterOp | None = None,
    ) -> "LensView":
        """Zero-copy lens reshape: updates projection mask and layout axes in place."""
        new_op = filter_op or self.filter_op
        if not 0 <= new_op.column_slot < 64:
            raise ValueError("column_slot out of 64-bit hot-column mask")
        new_mask = self.spec.projected_hot_mask | (1 << new_op.column_slot)
        self.spec = MeridianLensSpec(
            maru_ia_schema_hash=self.spec.maru_ia_schema_hash,
            projected_hot_mask=new_mask,
            overview_mode=overview or self.spec.overview_mode,
            detail_mode=detail or self.spec.detail_mode,
        )
        self.filter_op = new_op
        self.revision += 1
        return self


@dataclass
class StagedFeedforwardPill:
    """Peripheral non-disruptive speculative action staged in FsSemisolate (§10.5).

    Enforces linear resolution semantics: each pill can be committed (only under
    active F12 X-Ray with digest verification) or rewound exactly once.
    """
    pill_id: str
    task_label: str
    source_app: str
    changed_files: tuple[str, ...]
    required_caps: tuple[str, ...]
    semisolate_epoch: int
    diff_summary: str
    digest: str = ""
    resolved: bool = False
    committed: bool = False
    staged_at: float = field(default_factory=time.monotonic)

    def __post_init__(self):
        if not self.digest:
            payload = (
                f"{self.pill_id}|{self.task_label}|{self.source_app}|"
                f"{self.semisolate_epoch}|{','.join(self.changed_files)}|{self.diff_summary}"
            ).encode("utf-8")
            self.digest = hashlib.blake2s(payload, digest_size=16).hexdigest()

    @property
    def changed_files_count(self) -> int:
        return len(self.changed_files)


class FeedforwardTray:
    """Manages staged FsSemisolate pills in the Aegis Provenance Bar."""

    def __init__(self):
        self._pills: list[StagedFeedforwardPill] = []
        self._history: list[tuple[str, str, bool]] = []
        self._epoch = 100
        self.active_index: int | None = None

    @property
    def pending(self) -> list[StagedFeedforwardPill]:
        return [p for p in self._pills if not p.resolved]

    @property
    def selected(self) -> StagedFeedforwardPill | None:
        items = self.pending
        if not items:
            self.active_index = None
            return None
        idx = 0 if self.active_index is None else min(self.active_index, len(items) - 1)
        self.active_index = idx
        return items[idx]

    def stage(
        self,
        task_label: str,
        source_app: str,
        changed_files: tuple[str, ...],
        required_caps: tuple[str, ...],
        diff_summary: str,
    ) -> StagedFeedforwardPill:
        self._epoch += 1
        pill = StagedFeedforwardPill(
            pill_id=f"pill-{self._epoch}",
            task_label=task_label,
            source_app=source_app,
            changed_files=tuple(changed_files),
            required_caps=tuple(required_caps),
            semisolate_epoch=self._epoch,
            diff_summary=diff_summary,
        )
        self._pills.append(pill)
        self.active_index = len(self.pending) - 1
        return pill

    def cycle(self, step: int = 1) -> StagedFeedforwardPill | None:
        items = self.pending
        if not items:
            self.active_index = None
            return None
        cur = 0 if self.active_index is None else self.active_index
        self.active_index = (cur + step) % len(items)
        return items[self.active_index]

    def resolve(
        self,
        pill_id: str,
        *,
        commit: bool,
        xray_active: bool,
        observed_digest: str | None = None,
    ) -> tuple[bool, str]:
        target = next((p for p in self._pills if p.pill_id == pill_id and not p.resolved), None)
        if target is None:
            return False, "No active staged pill"
        if commit:
            if not xray_active:
                return False, "Commit requires active F12 X-Ray confirmation"
            digest = observed_digest if observed_digest is not None else target.digest
            if not hmac.compare_digest(target.digest, digest):
                return False, "Semisolate digest mismatch; commit refused"
            target.resolved = True
            target.committed = True
            self._history.append((target.pill_id, target.task_label, True))
            self.active_index = 0 if self.pending else None
            return True, f"Committed {target.task_label} (Oxbow epoch {target.semisolate_epoch})"
        target.resolved = True
        target.committed = False
        self._history.append((target.pill_id, target.task_label, False))
        self.active_index = 0 if self.pending else None
        return True, f"Rewound {target.task_label} (zero side effects)"


@dataclass(frozen=True, slots=True)
class TransclusionCard:
    """Cross-app live ViewHolderCap payload (e.g., GlassTerm TIL1 plot in Folio)."""
    card_id: str
    source_app: str
    title: str
    vrel_query: str
    samples: tuple[float, ...]
    unit: str = ""
    epoch: int = 1


def mason_tile_rects(arena, count: int, gap: int = 12):
    """Elastic MasonTile spatial tiling matching vesperglass/constellation/src/lib.ves."""
    from glass_manager import Rect

    if count <= 0:
        return []
    if count == 1:
        return [arena]
    if count == 2:
        half_w = (arena.w - gap) // 2
        return [
            Rect(arena.x, arena.y, half_w, arena.h),
            Rect(arena.x + half_w + gap, arena.y, arena.w - half_w - gap, arena.h),
        ]
    left_w = ((arena.w - gap) * 56) // 100
    right_w = arena.w - left_w - gap
    right_count = count - 1
    total_gaps = gap * (right_count - 1)
    slot_h = max(120, (arena.h - total_gaps) // right_count)
    rects = [Rect(arena.x, arena.y, left_w, arena.h)]
    for i in range(right_count):
        y = arena.y + i * (slot_h + gap)
        h = (arena.y + arena.h - y) if i + 1 == right_count else slot_h
        rects.append(Rect(arena.x + left_w + gap, y, right_w, max(100, h)))
    return rects


@dataclass(frozen=True, slots=True)
class PaletteItem:
    key: str
    title: str
    subtitle: str
    category: str
    action: str


class OmniPalette:
    """Super+K / Ctrl+K semantic command, app, and capability palette."""

    def __init__(self, items: tuple[PaletteItem, ...]):
        self.all_items = items
        self.open = False
        self.query = ""
        self.selected = 0

    def toggle(self, force: bool | None = None):
        self.open = (not self.open) if force is None else force
        self.query = ""
        self.selected = 0

    def matches(self) -> list[PaletteItem]:
        q = self.query.strip().lower()
        if not q:
            return list(self.all_items)
        scored = []
        for item in self.all_items:
            hay = f"{item.title} {item.subtitle} {item.category}".lower()
            if q in hay:
                rank = 0 if item.title.lower().startswith(q) else 1
                scored.append((rank, item))
        scored.sort(key=lambda pair: (pair[0], pair[1].title))
        return [item for _, item in scored]

    def current(self) -> PaletteItem | None:
        items = self.matches()
        if not items:
            return None
        self.selected = max(0, min(self.selected, len(items) - 1))
        return items[self.selected]

    def insert(self, text: str) -> bool:
        if not self.open or not text or len(self.query) + len(text) > 80:
            return False
        if any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in text):
            return False
        self.query += text
        self.selected = 0
        return True

    def key(self, key: str) -> tuple[bool, PaletteItem | None]:
        """Handle key in palette. Returns (handled, chosen_item_or_None)."""
        if not self.open:
            return False, None
        if key == "escape":
            self.toggle(False)
            return True, None
        if key == "backspace":
            self.query = self.query[:-1]
            self.selected = 0
            return True, None
        if key in ("up", "down"):
            items = self.matches()
            if items:
                delta = 1 if key == "down" else -1
                self.selected = (self.selected + delta) % len(items)
            return True, None
        if key == "return":
            chosen = self.current()
            self.toggle(False)
            return True, chosen
        return True, None
