"""Cartograph (@nocturne/cartograph): Semantic & provenance file explorer (§10.5).

Implements Meridian 3-axis malleability (MillerColumns, AoSoAGrid, SpatialGraph,
VectorPlot + InlinePeek/SplitRight/SplitBottom/CanvasFocus), Sculpin visual
filtering emitting live `|> vrel` queries, an Oxbow epoch time-slider, and
FsSemisolate batch-rename staging into StagedFeedforwardPills.
"""
from dataclasses import dataclass
from pathlib import Path

from glass_art import MOON, TEAL, circle, segment
from glass_chrome import (
    FAINT, GREEN, MUTED, RULE, TEXT, VIOLET, WARM, cell, inset, label, mono,
)
from glass_constellation import (
    DetailPlacement, DomainKind, LensView, MeridianLensSpec, OverviewLayout,
    SculptedFilterOp,
)
from glass_manager import Rect
from glass_terminal import printable


@dataclass(frozen=True, slots=True)
class Entry:
    path: str
    name: str
    folder: str
    kind: str
    size: int
    epoch: int
    parent_epoch: int
    digest: str
    cap_tag: str


DEFAULT_ENTRIES = (
    Entry("vesperglass/src/lib.ves", "lib.ves", "vesperglass", "vesper", 8062, 42, 39, "8a4f2c11", "RO"),
    Entry("vesperglass/constellation/src/lib.ves", "constellation.ves", "vesperglass", "vesper", 6735, 44, 42, "d91e5b04", "RW"),
    Entry("vesperglass/seat/src/lib.ves", "seat.ves", "vesperglass", "vesper", 5412, 41, 38, "3c7b90ae", "RO"),
    Entry("vesperglass/layout/src/lib.ves", "layout.ves", "vesperglass", "vesper", 3840, 40, 38, "51f0a8c2", "RO"),
    Entry("aegis/oci-runtime.ves", "oci-runtime.ves", "aegis", "vesper", 14220, 43, 41, "e4c81290", "RW"),
    Entry("aegis/linux-abi-sentry.ves", "linux-abi-sentry.ves", "aegis", "vesper", 11880, 43, 40, "a19d447b", "RO"),
    Entry("crucible/wayland-bridge.ves", "wayland-bridge.ves", "crucible", "vesper", 9420, 44, 43, "7b02ef19", "RW"),
    Entry("examples/evening/src/lib.ves", "evening.ves", "examples", "vesper", 2480, 39, 36, "94d120fa", "RO"),
    Entry("docs/nocturne.pdf", "nocturne.pdf", "docs", "pdf", 184320, 44, 43, "c0ffee42", "RO"),
    Entry("docs/cover.png", "cover.png", "docs", "image", 92410, 44, 42, "19ab8830", "RO"),
)

LAYOUT_NAMES = {
    OverviewLayout.MILLER_COLUMNS: "Miller",
    OverviewLayout.AOSOA_GRID: "16-Lane Grid",
    OverviewLayout.SPATIAL_GRAPH: "CoW Lineage",
    OverviewLayout.VECTOR_PLOT: "Vector Plot",
}

DETAIL_NAMES = {
    DetailPlacement.INLINE_PEEK: "Peek",
    DetailPlacement.SPLIT_RIGHT: "Split Right",
    DetailPlacement.SPLIT_BOTTOM: "Split Bottom",
    DetailPlacement.CANVAS_FOCUS: "Canvas",
}


def scan_directory(root: Path, limit: int = 48) -> tuple[Entry, ...]:
    items = []
    if not root.is_dir():
        return DEFAULT_ENTRIES
    epoch = 44
    for p in sorted(root.rglob("*")):
        if len(items) >= limit:
            break
        if not p.is_file() or any(part.startswith(".") or part == "build" for part in p.parts):
            continue
        rel = p.relative_to(root).as_posix()
        folder = p.parent.relative_to(root).as_posix() if p.parent != root else "."
        ext = p.suffix.lstrip(".") or "data"
        kind = "vesper" if ext == "ves" else "python" if ext == "py" else ext
        size = p.stat().st_size
        digest = f"{(hash(rel) & 0xffffffff):08x}"
        items.append(Entry(rel, p.name, folder, kind, size, epoch, max(1, epoch - 2), digest, "RO"))
    return tuple(items) or DEFAULT_ENTRIES


class CartographApp:
    label, domain, icon, accent = "Cartograph", "@nocturne/cartograph", "cartograph", TEAL
    domain_kind = DomainKind.NATIVE_VESPER

    def __init__(self, wallet=None, root: Path | None = None, *, tray=None):
        self.wallet = wallet
        self.tray = tray
        self.entries = scan_directory(root) if root is not None else DEFAULT_ENTRIES
        self.max_epoch = max(e.epoch for e in self.entries)
        self.min_epoch = min(e.epoch for e in self.entries)
        self.epoch_cursor = self.max_epoch
        self.lens = LensView(
            spec=MeridianLensSpec(
                maru_ia_schema_hash="maru:oxbow.v1",
                projected_hot_mask=0b1111,
                overview_mode=OverviewLayout.MILLER_COLUMNS,
                detail_mode=DetailPlacement.SPLIT_RIGHT,
            ),
            filter_op=SculptedFilterOp("size", 2, min_threshold=0, sort_descending=True),
        )
        self.folder_index = 0
        self.row_index = 0
        self.scroll_offset = 0
        self.counter = 1
        self.message = ""
        self._hit_targets = []

    @property
    def note(self):
        return f"{LAYOUT_NAMES[self.lens.spec.overview_mode]} · Oxbow Gen {self.epoch_cursor}"

    def version(self):
        return self.counter

    def _touch(self):
        self.counter += 1

    def poll(self):
        return False

    def badge(self):
        base = self.wallet.badge() if self.wallet and hasattr(self.wallet, "badge") else "Oxbow RO"
        return f"{base}   Epoch {self.epoch_cursor}   {self.lens.spec.maru_ia_schema_hash}"

    def filtered(self) -> list[Entry]:
        op = self.lens.filter_op
        rows = [
            e for e in self.entries
            if e.epoch <= self.epoch_cursor
            and e.size >= op.min_threshold
            and (not op.contains or op.contains.lower() in e.path.lower() or op.contains.lower() in e.kind.lower())
        ]
        key_fn = {
            "name": lambda e: e.name.lower(),
            "size": lambda e: e.size,
            "epoch": lambda e: e.epoch,
            "kind": lambda e: e.kind,
        }.get(op.column_name, lambda e: e.size)
        rows.sort(key=key_fn, reverse=op.sort_descending)
        return rows

    def folders(self) -> list[str]:
        seen = []
        for e in self.filtered():
            if e.folder not in seen:
                seen.append(e.folder)
        return seen

    def selected_entry(self) -> Entry | None:
        rows = self.filtered()
        if not rows:
            return None
        self.row_index = max(0, min(self.row_index, len(rows) - 1))
        return rows[self.row_index]

    def vrel_query(self) -> str:
        return self.lens.filter_op.to_vrel(f"oxbow.gen({self.epoch_cursor})")

    def has_selection(self):
        return self.selected_entry() is not None

    def selection(self, at):
        if at != self.version():
            return ""
        item = self.selected_entry()
        if item is None:
            return ""
        return f"{item.path}  # {self.vrel_query()}"

    def paste(self, document):
        return self.insert(document.text)

    def insert(self, text):
        cleaned = printable(text).strip()
        if not cleaned or len(cleaned) > 48:
            return False
        op = self.lens.filter_op
        new_op = SculptedFilterOp(
            op.column_name, op.column_slot, op.min_threshold, op.max_threshold,
            contains=cleaned, sort_descending=op.sort_descending,
        )
        self.lens.reshape_without_copy(filter_op=new_op)
        self.row_index = 0
        self._touch()
        return True

    def scroll(self, amount):
        rows = self.filtered()
        if rows:
            self.row_index = max(0, min(len(rows) - 1, self.row_index + amount))
            self._touch()

    def cycle_overview(self):
        order = tuple(OverviewLayout)
        nxt = order[(order.index(self.lens.spec.overview_mode) + 1) % len(order)]
        self.lens.reshape_without_copy(overview=nxt)
        self._touch()

    def cycle_detail(self):
        order = tuple(DetailPlacement)
        nxt = order[(order.index(self.lens.spec.detail_mode) + 1) % len(order)]
        self.lens.reshape_without_copy(detail=nxt)
        self._touch()

    def toggle_size_filter(self):
        op = self.lens.filter_op
        nxt = 0 if op.min_threshold >= 8192 else (4096 if op.min_threshold == 0 else 8192)
        self.lens.reshape_without_copy(
            filter_op=SculptedFilterOp("size", 2, min_threshold=nxt, contains=op.contains, sort_descending=op.sort_descending)
        )
        self.row_index = 0
        self._touch()

    def toggle_sort(self):
        op = self.lens.filter_op
        self.lens.reshape_without_copy(
            filter_op=SculptedFilterOp(op.column_name, op.column_slot, op.min_threshold, op.max_threshold,
                                       contains=op.contains, sort_descending=not op.sort_descending)
        )
        self._touch()

    def stage_batch_rename(self):
        rows = self.filtered()
        if not rows or self.tray is None:
            self.message = "No matching entries to stage"
            self._touch()
            return None
        targets = tuple(e.path for e in rows[:4])
        pill = self.tray.stage(
            task_label=f"Cartograph batch rename ({len(targets)} files)",
            source_app=self.label,
            changed_files=targets,
            required_caps=("FsSemisolate", "Oxbow.Write"),
            diff_summary=f"Apply vrel tag suffix across {len(targets)} Oxbow entries at Gen {self.epoch_cursor}",
        )
        self.message = f"Staged {pill.pill_id} in Semisolate tray (F12 to commit)"
        self._touch()
        return pill

    def key(self, key, ctrl, shift):
        if key == "tab":
            self.cycle_overview()
            return True
        if key == "d" and ctrl:
            self.cycle_detail()
            return True
        if key == "s" and not ctrl:
            self.toggle_sort()
            return True
        if key == "f" and not ctrl:
            self.toggle_size_filter()
            return True
        if key == "r" and ctrl:
            self.stage_batch_rename()
            return True
        if key == "backspace":
            op = self.lens.filter_op
            if op.contains:
                self.lens.reshape_without_copy(
                    filter_op=SculptedFilterOp(op.column_name, op.column_slot, op.min_threshold,
                                               contains="", sort_descending=op.sort_descending)
                )
                self._touch()
                return True
        if key in ("left", "right") and ctrl:
            step = -1 if key == "left" else 1
            self.epoch_cursor = max(self.min_epoch, min(self.max_epoch, self.epoch_cursor + step))
            self._touch()
            return True
        if key in ("up", "down"):
            self.scroll(-1 if key == "up" else 1)
            return True
        return False

    def pointer(self, phase, x, y, *, ctrl=False, shift=False):
        if phase != "down":
            return
        for rect, action, payload in self._hit_targets:
            if rect.has(x, y):
                if action == "overview":
                    self.lens.reshape_without_copy(overview=payload)
                elif action == "row":
                    self.row_index = payload
                elif action == "epoch":
                    self.epoch_cursor = payload
                elif action == "stage":
                    self.stage_batch_rename()
                self._touch()
                return

    def paint(self, scene, box, active, clock):
        x, y, w, h = box.x, box.y, box.w, box.h
        self._hit_targets = []
        scene.rect(x, y, w, h, "0c1520")

        # Top Meridian Lens + Oxbow Time-Slider bar
        top_h = 40
        scene.rect(x, y, w, top_h, "142130")
        scene.rect(x, y + top_h - 1, w, 1, RULE)
        bx = x + 12
        for mode in OverviewLayout:
            name = LAYOUT_NAMES[mode]
            bw = max(66, len(name) * 7 + 18)
            rect = Rect(bx, y + 7, bw, 26)
            selected = self.lens.spec.overview_mode == mode
            inset(scene, rect, "1c3d4a" if selected else "101b27", TEAL if selected else RULE, 7)
            label(scene, rect.x + 9, rect.y + 17, name, MOON if selected else MUTED, 11.5, 1)
            self._hit_targets.append((rect, "overview", mode))
            bx += bw + 6
        if w >= 560:
            slider_x = max(bx + 12, x + w - 210)
            label(scene, slider_x, y + 24, f"Oxbow Gen {self.epoch_cursor}", WARM, 12, 1)
            bar_x = slider_x + 96
            bar_w = max(50, x + w - bar_x - 16)
            scene.rect(bar_x, y + 18, bar_w, 4, RULE, 2)
            span = max(1, self.max_epoch - self.min_epoch)
            frac = (self.epoch_cursor - self.min_epoch) / span
            scene.rect(bar_x, y + 18, max(4, bar_w * frac), 4, WARM, 2)
            circle(scene, bar_x + bar_w * frac, y + 20, 5, MOON)

        # Body area: Overview + optional Detail pane
        foot_h = 34
        body_y = y + top_h
        body_h = max(60, h - top_h - foot_h)
        rows = self.filtered()
        entry = self.selected_entry()

        split_right = self.lens.spec.detail_mode == DetailPlacement.SPLIT_RIGHT and w >= 520
        detail_w = min(240, w // 3) if split_right else 0
        main_w = w - detail_w

        mode = self.lens.spec.overview_mode
        if mode == OverviewLayout.MILLER_COLUMNS:
            col1_w = min(150, main_w // 3)
            scene.rect(x + col1_w, body_y, 1, body_h, RULE)
            for i, folder in enumerate(self.folders()[:max(1, (body_h - 16) // 24)]):
                fy = body_y + 10 + i * 24
                active_f = entry is not None and entry.folder == folder
                if active_f:
                    scene.rect(x + 6, fy, col1_w - 12, 22, "183140", 5)
                mono(scene, x + 14, fy + 15, printable(folder)[:16], TEAL if active_f else MUTED, 12)
            list_x = x + col1_w + 8
            list_w = main_w - col1_w - 14
            for i, item in enumerate(rows[:max(1, (body_h - 16) // 26)]):
                ry = body_y + 10 + i * 26
                row_rect = Rect(list_x, ry, list_w, 24)
                chosen = i == self.row_index
                if chosen:
                    scene.rect(row_rect.x, row_rect.y, row_rect.w, row_rect.h, "1d3c4c", 5)
                mono(scene, list_x + 8, ry + 16, printable(item.name)[:24], MOON if chosen else TEXT, 12.5)
                size_str = f"{item.size:,} B"
                mono(scene, list_x + list_w - len(size_str) * cell(11.5) - 10, ry + 16, size_str, MUTED, 11.5)
                self._hit_targets.append((row_rect, "row", i))
        elif mode == OverviewLayout.AOSOA_GRID:
            # 16-lane TiledSeq columnar table view
            scene.rect(x, body_y, main_w, 24, "162637")
            mono(scene, x + 12, body_y + 16, "ENTRY", TEAL, 11.5)
            mono(scene, x + main_w // 2, body_y + 16, "SIZE", TEAL, 11.5)
            mono(scene, x + main_w - 110, body_y + 16, "GEN / CAP", TEAL, 11.5)
            for i, item in enumerate(rows[:max(1, (body_h - 30) // 24)]):
                ry = body_y + 26 + i * 24
                row_rect = Rect(x + 4, ry, main_w - 8, 22)
                if i == self.row_index:
                    scene.rect(row_rect.x, row_rect.y, row_rect.w, row_rect.h, "1d3c4c", 4)
                elif i % 2:
                    scene.rect(row_rect.x, row_rect.y, row_rect.w, row_rect.h, "101c2a", 2)
                mono(scene, x + 12, ry + 15, printable(item.path)[:28], MOON if i == self.row_index else TEXT, 12)
                mono(scene, x + main_w // 2, ry + 15, f"{item.size:,}", WARM, 12)
                mono(scene, x + main_w - 110, ry + 15, f"g{item.epoch} · {item.cap_tag}", GREEN if item.cap_tag == "RW" else MUTED, 11.5)
                self._hit_targets.append((row_rect, "row", i))
        elif mode == OverviewLayout.SPATIAL_GRAPH:
            # Copy-on-Write Oxbow lineage graph
            nodes = rows[:6]
            for i, item in enumerate(nodes):
                nx = x + 44 + (i % 3) * max(110, (main_w - 100) // 3)
                ny = body_y + 52 + (i // 3) * 86
                if i > 0:
                    px = x + 44 + ((i - 1) % 3) * max(110, (main_w - 100) // 3)
                    py = body_y + 52 + ((i - 1) // 3) * 86
                    segment(scene, [(px + 42, py + 18), (nx, ny + 18)], "335669", 1.5)
                card = Rect(nx, ny, 108, 42)
                chosen = i == self.row_index
                inset(scene, card, "183344" if chosen else "12202f", TEAL if chosen else RULE, 8)
                mono(scene, nx + 8, ny + 17, printable(item.name)[:13], MOON, 11)
                mono(scene, nx + 8, ny + 33, f"g{item.parent_epoch}→g{item.epoch}", VIOLET, 10.5)
                self._hit_targets.append((card, "row", i))
        else:
            # VectorPlot distribution of entry sizes
            max_sz = max((e.size for e in rows), default=1)
            bar_area_h = max(40, body_h - 46)
            for i, item in enumerate(rows[:10]):
                bw = max(16, (main_w - 40) // max(1, min(len(rows), 10)) - 8)
                bx = x + 20 + i * (bw + 8)
                bh = max(6, int(bar_area_h * item.size / max_sz))
                by = body_y + body_h - 24 - bh
                chosen = i == self.row_index
                scene.rect(bx, by, bw, bh, TEAL if chosen else "285b6e", 3)
                self._hit_targets.append((Rect(bx, body_y + 12, bw, body_h - 24), "row", i))

        if split_right and entry is not None:
            dx = x + main_w
            scene.rect(dx, body_y, detail_w, body_h, "101b29")
            scene.rect(dx, body_y, 1, body_h, RULE)
            label(scene, dx + 14, body_y + 24, "PROVENANCE", TEAL, 11.5, 1, 0.8)
            mono(scene, dx + 14, body_y + 48, printable(entry.name)[:24], MOON, 13)
            mono(scene, dx + 14, body_y + 70, f"Size    {entry.size:,} B", TEXT, 12)
            mono(scene, dx + 14, body_y + 90, f"Epoch   Gen {entry.epoch} (← {entry.parent_epoch})", WARM, 12)
            mono(scene, dx + 14, body_y + 110, f"Digest  {entry.digest}", MUTED, 11.5)
            mono(scene, dx + 14, body_y + 130, f"Cap     {entry.cap_tag}", GREEN if entry.cap_tag == "RW" else TEAL, 12)
            btn = Rect(dx + 14, body_y + 152, detail_w - 28, 28)
            inset(scene, btn, "1a3545", WARM, 7)
            label(scene, btn.x + 10, btn.y + 18, "Stage Batch Rename", WARM, 11.5, 1)
            self._hit_targets.append((btn, "stage", None))

        # Bottom Sculpin live |> vrel synthesis bar
        fy = y + h - foot_h
        scene.rect(x, fy, w, foot_h, "121f2d")
        scene.rect(x, fy, w, 1, RULE)
        vrel = self.vrel_query()
        max_chars = max(12, int((w - 140) // cell(11.5)))
        mono(scene, x + 12, fy + 21, vrel[:max_chars], TEAL, 11.5)
        if w >= 360:
            mono(scene, x + w - 122, fy + 21, "Tab  Lens · Ctrl+R", MUTED, 11)
