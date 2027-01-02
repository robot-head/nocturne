"""Loupe (@nocturne/loupe): Zero-copy PDF, vector & media canvas with CRDT ink pins (§10.5).

Runs under capability_ceiling = ["Isa"] over verified NDF1/NVG1 buffers.
Supports pan/zoom, multi-page stepping, and anchored CRDT ink annotations.
"""
from dataclasses import dataclass

from glass_art import MOON, TEAL, circle, emblem, segment
from glass_chrome import (
    FAINT, GREEN, MUTED, RULE, TEXT, VIOLET, WARM, inset, label, mono,
)
from glass_constellation import DomainKind
from glass_manager import Rect


@dataclass(frozen=True, slots=True)
class InkPin:
    page: int
    nx: float  # normalized 0..1 on canvas
    ny: float
    note: str
    color: str = WARM


class LoupeApp:
    label, domain, icon, accent = "Loupe", "@nocturne/loupe", "loupe", VIOLET
    domain_kind = DomainKind.NATIVE_VESPER

    def __init__(self, wallet=None):
        self.wallet = wallet
        self.document_name = "nocturne-vesper-os-manuscript.pdf (NVG1)"
        self.page = 1
        self.total_pages = 81
        self.zoom = 100
        self.pins: list[InkPin] = [
            InkPin(1, 0.28, 0.34, "§10.5 Constellation shell"),
            InkPin(1, 0.66, 0.58, "NDF1 zero-copy buffer"),
        ]
        self.counter = 1
        self.message = ""
        self._canvas = None

    @property
    def note(self):
        return f"p.{self.page}/{self.total_pages} · {self.zoom}% · {len(self.pins)} pins"

    def version(self):
        return self.counter

    def _touch(self):
        self.counter += 1

    def poll(self):
        return False

    def badge(self):
        return f'Loupe   capability_ceiling=["Isa"]   NVG1/NDF1 Zero-Copy'

    def has_selection(self):
        return bool(self.pins)

    def selection(self, at):
        if at != self.version() or not self.pins:
            return ""
        page_pins = [p for p in self.pins if p.page == self.page] or self.pins
        return "\n".join(f"[p.{p.page} @ {p.nx:.2f},{p.ny:.2f}] {p.note}" for p in page_pins)

    def paste(self, document):
        text = document.text.strip()[:64]
        if not text:
            return False
        self.add_pin(0.5, 0.5, text)
        return True

    def insert(self, text):
        return False

    def add_pin(self, nx: float, ny: float, note: str | None = None):
        nx = max(0.05, min(0.95, nx))
        ny = max(0.05, min(0.95, ny))
        label_text = note or f"CRDT Pin #{len(self.pins) + 1}"
        self.pins.append(InkPin(self.page, nx, ny, label_text))
        self.message = f"Dropped {label_text} on page {self.page}"
        self._touch()

    def scroll(self, amount):
        self.page = max(1, min(self.total_pages, self.page + (1 if amount > 0 else -1)))
        self._touch()

    def key(self, key, ctrl, shift):
        if key in ("left", "pageup"):
            self.page = max(1, self.page - 1)
            self._touch()
            return True
        if key in ("right", "pagedown"):
            self.page = min(self.total_pages, self.page + 1)
            self._touch()
            return True
        if key in ("=", "+"):
            self.zoom = min(200, self.zoom + 15)
            self._touch()
            return True
        if key == "-":
            self.zoom = max(55, self.zoom - 15)
            self._touch()
            return True
        if key == "0":
            self.zoom = 100
            self._touch()
            return True
        if key == "p":
            self.add_pin(0.35 + (len(self.pins) * 0.11) % 0.5, 0.30 + (len(self.pins) * 0.13) % 0.45)
            return True
        return False

    def pointer(self, phase, x, y, *, ctrl=False, shift=False):
        if phase == "down" and self._canvas and self._canvas.has(x, y):
            nx = (x - self._canvas.x) / max(1, self._canvas.w)
            ny = (y - self._canvas.y) / max(1, self._canvas.h)
            self.add_pin(nx, ny)

    def paint(self, scene, box, active, clock):
        x, y, w, h = box.x, box.y, box.w, box.h
        scene.rect(x, y, w, h, "0b131d")

        # Top toolbar
        scene.rect(x, y, w, 36, "142130")
        scene.rect(x, y + 35, w, 1, RULE)
        mono(scene, x + 14, y + 22, self.document_name[:max(14, (w - 180) // 8)], MOON, 12)
        mono(scene, x + w - 156, y + 22, f"Page {self.page}/{self.total_pages} · {self.zoom}%", TEAL, 11.5)

        # Scaled vector page preview
        pad = 24
        avail_w, avail_h = max(120, w - 2 * pad), max(100, h - 36 - 32 - 2 * pad)
        scale = self.zoom / 100.0
        pw = min(avail_w, int(avail_h * 0.76 * scale))
        ph = min(avail_h, int(avail_h * scale))
        px = x + (w - pw) // 2
        py = y + 36 + pad + (avail_h - ph) // 2
        canvas = Rect(px, py, max(100, pw), max(80, ph))
        self._canvas = canvas
        inset(scene, canvas, "132030", "354c61", 6)

        # Render schematic vector document lines + Nocturne emblem on page 1
        if self.page == 1:
            emblem(scene, canvas.x + canvas.w // 2 - 28, canvas.y + 18, 56, "132030")
            label(scene, canvas.x + 22, canvas.y + 96, "Nocturne / Vesper OS", MOON, 14, 1)
            mono(scene, canvas.x + 22, canvas.y + 116, "Verified NVG1 Vector Surface", TEAL, 11)
            for i in range(5):
                ly = canvas.y + 136 + i * 16
                if ly < canvas.y + canvas.h - 14:
                    scene.rect(canvas.x + 22, ly, max(40, canvas.w - 44 - (i % 3) * 28), 4, "273b4f", 2)
        else:
            label(scene, canvas.x + 20, canvas.y + 28, f"Page {self.page} · Verified NDF1/NVG1", MOON, 13, 1)
            for i in range(7):
                ly = canvas.y + 48 + i * 18
                if ly < canvas.y + canvas.h - 14:
                    scene.rect(canvas.x + 20, ly, max(40, canvas.w - 40 - (i % 2) * 32), 5, "25394d", 2)

        # Draw CRDT ink pins anchored on this page
        for pin in self.pins:
            if pin.page != self.page:
                continue
            cx = canvas.x + int(pin.nx * canvas.w)
            cy = canvas.y + int(pin.ny * canvas.h)
            circle(scene, cx, cy, 6, pin.color)
            circle(scene, cx, cy, 2.5, "0b131d")
            tag_w = min(150, len(pin.note) * 7 + 14)
            tx = min(canvas.x + canvas.w - tag_w - 4, cx + 10)
            ty = max(canvas.y + 4, cy - 11)
            inset(scene, Rect(tx, ty, tag_w, 22), "101f2d", pin.color, 5)
            mono(scene, tx + 7, ty + 14, pin.note[:19], MOON, 10.5)

        fy = y + h - 32
        scene.rect(x, fy, w, 32, "121f2d")
        scene.rect(x, fy, w, 1, RULE)
        mono(scene, x + 14, fy + 20, "←/→  Page    +/-  Zoom    Click or P  Drop CRDT Ink Pin", MUTED, 11.5)
