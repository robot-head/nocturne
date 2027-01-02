"""Observatory (@nocturne/observatory): Live @realtime telemetry & Aegis control (§10.5).

Visualizes Nucleus 64-slot Capability Derivation Trees (CDTs), IoReap zero-copy
DMA ring utilization, bare-metal Apple M4 (AGX/SME2) & Intel x86_64 + RTX 4090
(AD102 GSP-RM/TSG) metrics, and Aegis OCI v1.1 container capsules with one-click
snapshot rollback.
"""
from dataclasses import dataclass

from glass_art import MOON, TEAL, arc, circle
from glass_chrome import (
    FAINT, GREEN, MUTED, RED, RULE, TEXT, VIOLET, WARM, inset, label, mono,
)
from glass_constellation import DomainKind
from glass_manager import Rect


@dataclass
class CapsuleMetric:
    name: str
    tier: str
    status: str
    cpu_pct: int
    mem_mib: int
    epoch: int
    snapshots: int


class ObservatoryApp:
    label, domain, icon, accent = "Observatory", "@nocturne/observatory", "observatory", WARM
    domain_kind = DomainKind.AEGIS_LINUX

    def __init__(self, wallet=None, *, tray=None):
        self.wallet = wallet
        self.tray = tray
        self.capsules = [
            CapsuleMetric("crucible-dev", "Tier-1 LinuxAbiSentry", "running", 14, 184, 18, 4),
            CapsuleMetric("oci-postgres16", "Tier-2 HardwareHvCapsule", "running", 9, 412, 12, 6),
            CapsuleMetric("oci-rust-ci", "Tier-1 LinuxAbiSentry", "paused", 0, 96, 9, 3),
        ]
        self.selected_idx = 0
        self.hw_profile = 0  # 0 = Apple M4 (apple,t8132), 1 = x86_64 + RTX 4090 (AD102)
        self.cdt_used = 27
        self.cdt_total = 64
        self.ioreap_fill = 0.34
        self.frame_ms = (4.1, 4.3, 4.0, 4.6, 4.2, 4.1, 4.4, 4.2, 4.0, 4.3, 4.1, 4.2)
        self.counter = 1
        self.message = ""
        self._hits = []

    @property
    def note(self):
        hw = "M4 AGX/SME2" if self.hw_profile == 0 else "x86_64 + RTX 4090 AD102"
        return f"120 Hz · {hw}"

    def version(self):
        return self.counter

    def _touch(self):
        self.counter += 1

    def poll(self):
        return False

    def badge(self):
        return f"Observatory   CDT {self.cdt_used}/{self.cdt_total}   IoReap {int(self.ioreap_fill*100)}%"

    def has_selection(self):
        return bool(self.capsules)

    def selection(self, at):
        if at != self.version() or not self.capsules:
            return ""
        c = self.capsules[self.selected_idx]
        return f"aegis:{c.name} ({c.tier}) status={c.status} epoch={c.epoch} mem={c.mem_mib}MiB"

    def paste(self, document):
        return False

    def insert(self, text):
        return False

    def scroll(self, amount):
        if self.capsules:
            self.selected_idx = max(0, min(len(self.capsules) - 1, self.selected_idx + amount))
            self._touch()

    def rollback_selected(self):
        c = self.capsules[self.selected_idx]
        if c.epoch <= 1:
            self.message = f"{c.name} already at genesis epoch"
            self._touch()
            return False
        prev = c.epoch - 1
        if self.tray is not None:
            self.tray.stage(
                task_label=f"Aegis rollback {c.name} → Gen {prev}",
                source_app=self.label,
                changed_files=(f"aegis/{c.name}/rootfs.oxbow",),
                required_caps=("Aegis.Admin", "Oxbow.Rollback"),
                diff_summary=f"Restore {c.name} ({c.tier}) from epoch {c.epoch} to {prev}",
            )
            self.message = f"Staged rollback for {c.name} → Gen {prev} (F12 to commit)"
        else:
            c.epoch = prev
            self.message = f"Rolled back {c.name} to epoch {c.epoch}"
        self._touch()
        return True

    def key(self, key, ctrl, shift):
        if key in ("up", "down"):
            self.scroll(-1 if key == "up" else 1)
            return True
        if key == "tab":
            self.hw_profile = 1 - self.hw_profile
            self._touch()
            return True
        if key == "r":
            self.rollback_selected()
            return True
        return False

    def pointer(self, phase, x, y, *, ctrl=False, shift=False):
        if phase != "down":
            return
        for rect, action, payload in self._hits:
            if rect.has(x, y):
                if action == "select":
                    self.selected_idx = payload
                elif action == "hw":
                    self.hw_profile = payload
                elif action == "rollback":
                    self.rollback_selected()
                self._touch()
                return

    def paint(self, scene, box, active, clock):
        x, y, w, h = box.x, box.y, box.w, box.h
        self._hits = []
        scene.rect(x, y, w, h, "0c1520")

        # Hardware profile header
        scene.rect(x, y, w, 38, "142130")
        scene.rect(x, y + 37, w, 1, RULE)
        for idx, title in ((0, "Apple M4 (AGX / SME2)"), (1, "Intel x86_64 + RTX 4090 (AD102)")):
            bw = 186 if idx == 0 else 236
            bx = x + 12 + (0 if idx == 0 else 194)
            r = Rect(bx, y + 6, bw, 26)
            sel = self.hw_profile == idx
            inset(scene, r, "243444" if sel else "101b27", WARM if sel else RULE, 7)
            label(scene, r.x + 10, r.y + 17, title, MOON if sel else MUTED, 11.5, 1)
            self._hits.append((r, "hw", idx))

        # Top telemetry cards: CDT 64-slot ring + IoReap DMA + Accelerator
        cy = y + 48
        card_h = 118
        col_w = max(140, (w - 40) // 3)
        # Card 1: Nucleus 64-slot CDT Sunburst
        c1 = Rect(x + 12, cy, col_w, card_h)
        inset(scene, c1, "101d2b", RULE, 10)
        label(scene, c1.x + 12, c1.y + 20, "NUCLEUS CDT (64 SLOTS)", TEAL, 11, 1)
        cx, rcy = c1.x + 48, c1.y + 70
        circle(scene, cx, rcy, 28, "1e3244", stroke=7)
        frac = self.cdt_used / self.cdt_total
        scene.path(arc(cx, rcy, 28, -1.57, -1.57 + 6.283 * frac), TEAL, stroke=7)
        mono(scene, cx - 14, rcy + 4, f"{self.cdt_used}/64", MOON, 11)
        mono(scene, c1.x + 90, c1.y + 58, "Linear: 19", TEXT, 11.5)
        mono(scene, c1.x + 90, c1.y + 76, "Sealed:  8", VIOLET, 11.5)
        mono(scene, c1.x + 90, c1.y + 94, "Free:   37", MUTED, 11.5)

        # Card 2: IoReap Zero-Copy DMA Rings
        c2 = Rect(c1.x + col_w + 8, cy, col_w, card_h)
        inset(scene, c2, "101d2b", RULE, 10)
        label(scene, c2.x + 12, c2.y + 20, "IOREAP DMA RINGS", GREEN, 11, 1)
        for row_i, (ring_name, pct, clr) in enumerate((
            ("NVMe SQ/CQ", 0.34, TEAL),
            ("Vello Compute", 0.62, WARM),
            ("Aegis VirtIO", 0.21, VIOLET),
        )):
            ry = c2.y + 42 + row_i * 24
            mono(scene, c2.x + 12, ry + 8, ring_name, TEXT, 11)
            bar_x = c2.x + 108
            bar_w = max(24, c2.w - 122)
            scene.rect(bar_x, ry, bar_w, 8, "1b2d3e", 4)
            scene.rect(bar_x, ry, max(4, bar_w * pct), 8, clr, 4)

        # Card 3: Bare-metal GPU / SME2 / GSP-RM
        c3 = Rect(c2.x + col_w + 8, cy, max(120, x + w - 12 - (c2.x + col_w + 8)), card_h)
        inset(scene, c3, "101d2b", RULE, 10)
        if self.hw_profile == 0:
            label(scene, c3.x + 12, c3.y + 20, "APPLE M4 · T8132", WARM, 11, 1)
            mono(scene, c3.x + 12, c3.y + 48, "AGX UAT:   16 KiB pages", TEXT, 11.5)
            mono(scene, c3.x + 12, c3.y + 68, "SME2 ZA:   guarded (active)", GREEN, 11.5)
            mono(scene, c3.x + 12, c3.y + 88, "Scanout:   120 Hz ProMotion", TEAL, 11.5)
        else:
            label(scene, c3.x + 12, c3.y + 20, "RTX 4090 · AD102", WARM, 11, 1)
            mono(scene, c3.x + 12, c3.y + 48, "GSP-RM:    signed FW ok", GREEN, 11.5)
            mono(scene, c3.x + 12, c3.y + 68, "TSG Queue: 41% util (38C)", TEAL, 11.5)
            mono(scene, c3.x + 12, c3.y + 88, "VT-d IOMMU: scalable PASID", VIOLET, 11.5)

        # Bottom table: Aegis OCI v1.1 Container Capsules
        ty = cy + card_h + 14
        label(scene, x + 14, ty + 14, "AEGIS BARE-METAL CONTAINERS", WARM, 11.5, 1)
        rb = Rect(x + w - 166, ty - 2, 154, 24)
        inset(scene, rb, "222f3d", WARM, 6)
        label(scene, rb.x + 12, rb.y + 16, "R  Stage Rollback", WARM, 11.5, 1)
        self._hits.append((rb, "rollback", None))

        for i, cap in enumerate(self.capsules):
            ry = ty + 28 + i * 32
            if ry + 28 > y + h - 34:
                break
            row_r = Rect(x + 12, ry, w - 24, 28)
            sel = i == self.selected_idx
            inset(scene, row_r, "193242" if sel else "101b28", WARM if sel else RULE, 6)
            dot_c = GREEN if cap.status == "running" else MUTED
            circle(scene, row_r.x + 14, row_r.y + 14, 4, dot_c)
            mono(scene, row_r.x + 26, row_r.y + 18, cap.name, MOON, 12)
            if w >= 480:
                mono(scene, row_r.x + 168, row_r.y + 18, cap.tier, MUTED, 11.5)
            stat = f"CPU {cap.cpu_pct}% · {cap.mem_mib} MiB · Gen {cap.epoch}"
            mono(scene, row_r.x + row_r.w - len(stat) * 7 - 12, row_r.y + 18, stat, TEAL, 11.5)
            self._hits.append((row_r, "select", i))

        # Footer
        fy = y + h - 32
        scene.rect(x, fy, w, 32, "121f2d")
        scene.rect(x, fy, w, 1, RULE)
        mono(scene, x + 14, fy + 20, "Tab  Switch Target    ↑/↓  Select Capsule    R  Stage Rollback", MUTED, 11.5)
