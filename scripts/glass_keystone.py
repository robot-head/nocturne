"""Keystone (@nocturne/keystone): ConstTime X-Ray vault & Astral A/B boot timeline (§10.5).

Manages ML-KEM-1024 / ML-DSA-87 passkeys with TelemetryAttr::Redacted masking
and visualizes verified Astral A/B boot generations with CBOM diffs and logos42
proof-seal badges.
"""
from dataclasses import dataclass

from glass_art import MOON, TEAL, circle
from glass_chrome import (
    FAINT, GREEN, MUTED, RULE, TEXT, VIOLET, WARM, inset, label, mono,
)
from glass_constellation import DomainKind
from glass_manager import Rect


@dataclass(frozen=True, slots=True)
class KeyEntry:
    alias: str
    algorithm: str
    scope: str
    fingerprint: str
    secret_preview: str


@dataclass(frozen=True, slots=True)
class BootGeneration:
    gen: int
    slot: str
    kernel_digest: str
    cbom_delta: str
    logos_verified: bool
    active: bool = False


DEFAULT_KEYS = (
    KeyEntry("nocturne-root-seal", "ML-DSA-87", "Astral Boot / Logos42", "d4:9a:1e:88:3b:02", "ml-dsa87:pk:0x9f4a...7c21"),
    KeyEntry("oxbow-vault-kem", "ML-KEM-1024", "Oxbow Envelope", "71:c0:44:ef:19:aa", "ml-kem1024:ek:0x44b0...10e8"),
    KeyEntry("aegis-oci-signing", "Ed25519+ML-DSA", "Aegis OCI Images", "0e:b7:51:22:9c:4d", "hybrid:sig:0x77e2...9a04"),
    KeyEntry("github-passkey", "WebAuthn / FIDO2", "Lumen Origin Grant", "aa:12:6c:f0:81:5e", "fido2:cred:0x12c8...ff30"),
)

DEFAULT_BOOTS = (
    BootGeneration(44, "Slot B", "b3:9e82f1c4a017", "+constellation-shell +aegis-v1.1", True, True),
    BootGeneration(43, "Slot A", "b3:7c1049de22b8", "+crucible-linux +wayland-bridge", True, False),
    BootGeneration(42, "Archive", "b3:51af083c9940", "+m4-t8132-16k +ad102-gsp", True, False),
)


class KeystoneApp:
    label, domain, icon, accent = "Keystone", "@nocturne/keystone", "keystone", GREEN
    domain_kind = DomainKind.KEYSTONE_SECRET

    def __init__(self, wallet=None, *, tray=None):
        self.wallet = wallet
        self.tray = tray
        self.keys = DEFAULT_KEYS
        self.boots = DEFAULT_BOOTS
        self.tab = 0  # 0 = Keyring, 1 = Astral A/B Boot Timeline
        self.selected_idx = 0
        self.revealed = False
        self.counter = 1
        self.message = ""
        self._hits = []

    @property
    def note(self):
        return "ML-KEM / ML-DSA · Redacted" if not self.revealed else "X-Ray ConstTime Reveal"

    def version(self):
        return self.counter

    def _touch(self):
        self.counter += 1

    def poll(self):
        return False

    def badge(self):
        return "Keystone   ConstTime @== 1   TelemetryAttr::Redacted"

    def has_selection(self):
        return True

    def selection(self, at):
        if at != self.version():
            return ""
        if self.tab == 0:
            k = self.keys[self.selected_idx % len(self.keys)]
            return f"{k.alias} ({k.algorithm}) fp={k.fingerprint}"
        b = self.boots[self.selected_idx % len(self.boots)]
        return f"Astral Gen {b.gen} ({b.slot}) {b.kernel_digest} logos42=verified"

    def paste(self, document):
        return False

    def insert(self, text):
        return False

    def scroll(self, amount):
        n = len(self.keys) if self.tab == 0 else len(self.boots)
        self.selected_idx = max(0, min(n - 1, self.selected_idx + amount))
        self._touch()

    def stage_boot_switch(self):
        b = self.boots[self.selected_idx % len(self.boots)]
        if b.active:
            self.message = f"Gen {b.gen} is already the active Astral slot"
            self._touch()
            return None
        if self.tray is not None:
            pill = self.tray.stage(
                task_label=f"Astral switch boot → Gen {b.gen} ({b.slot})",
                source_app=self.label,
                changed_files=(f"astral/boot-gen-{b.gen}.cbom",),
                required_caps=("Astral.BootSelect", "Keystone.Seal"),
                diff_summary=f"Stage verified logos42 boot slot {b.slot} ({b.kernel_digest})",
            )
            self.message = f"Staged {pill.pill_id} for Gen {b.gen} (F12 to commit)"
            self._touch()
            return pill
        return None

    def key(self, key, ctrl, shift):
        if key == "tab":
            self.tab = 1 - self.tab
            self.selected_idx = 0
            self._touch()
            return True
        if key in ("up", "down"):
            self.scroll(-1 if key == "up" else 1)
            return True
        if key == "v" and not ctrl:
            self.revealed = not self.revealed
            self._touch()
            return True
        if key == "return" and self.tab == 1:
            self.stage_boot_switch()
            return True
        return False

    def pointer(self, phase, x, y, *, ctrl=False, shift=False):
        if phase != "down":
            return
        for rect, action, payload in self._hits:
            if rect.has(x, y):
                if action == "tab":
                    self.tab = payload
                    self.selected_idx = 0
                elif action == "row":
                    self.selected_idx = payload
                elif action == "reveal":
                    self.revealed = not self.revealed
                elif action == "boot":
                    self.stage_boot_switch()
                self._touch()
                return

    def paint(self, scene, box, active, clock):
        x, y, w, h = box.x, box.y, box.w, box.h
        self._hits = []
        scene.rect(x, y, w, h, "0c1520")

        # Tabs
        scene.rect(x, y, w, 38, "142130")
        scene.rect(x, y + 37, w, 1, RULE)
        for idx, title in ((0, "Post-Quantum Keyring"), (1, "Astral A/B Boot Timeline")):
            bw = 178 if idx == 0 else 198
            bx = x + 12 + (0 if idx == 0 else 186)
            r = Rect(bx, y + 6, bw, 26)
            sel = self.tab == idx
            inset(scene, r, "17362b" if sel else "101b27", GREEN if sel else RULE, 7)
            label(scene, r.x + 12, r.y + 17, title, MOON if sel else MUTED, 11.5, 1)
            self._hits.append((r, "tab", idx))

        if self.tab == 0:
            rb = Rect(x + w - 134, y + 6, 122, 26)
            inset(scene, rb, "193028" if self.revealed else "101b27", GREEN if self.revealed else RULE, 7)
            label(scene, rb.x + 10, rb.y + 17, "V  Hide Mask" if self.revealed else "V  Peek Key", GREEN, 11.5, 1)
            self._hits.append((rb, "reveal", None))

            for i, k in enumerate(self.keys):
                ry = y + 52 + i * 54
                if ry + 48 > y + h - 34:
                    break
                r = Rect(x + 14, ry, w - 28, 46)
                sel = i == self.selected_idx
                inset(scene, r, "142d26" if sel else "101b28", GREEN if sel else RULE, 8)
                mono(scene, r.x + 14, r.y + 18, k.alias, MOON, 12.5)
                mono(scene, r.x + 190, r.y + 18, k.algorithm, GREEN, 11.5)
                val = k.secret_preview if self.revealed else "•••••••••••••• (TelemetryAttr::Redacted)"
                mono(scene, r.x + 14, r.y + 36, f"{k.scope}  ·  {val}", WARM if self.revealed else MUTED, 11)
                self._hits.append((r, "row", i))
        else:
            for i, b in enumerate(self.boots):
                ry = y + 54 + i * 64
                if ry + 56 > y + h - 34:
                    break
                r = Rect(x + 14, ry, w - 28, 54)
                sel = i == self.selected_idx
                inset(scene, r, "142d26" if sel else "101b28", GREEN if (sel or b.active) else RULE, 8)
                circle(scene, r.x + 18, r.y + 27, 5, GREEN if b.active else TEAL)
                mono(scene, r.x + 32, r.y + 21, f"Gen {b.gen}  ·  {b.slot}" + ("  [ACTIVE]" if b.active else ""), MOON, 12.5)
                mono(scene, r.x + 32, r.y + 41, f"{b.kernel_digest}   {b.cbom_delta}", MUTED, 11.5)
                if b.logos_verified and w >= 420:
                    badge_r = Rect(r.x + r.w - 116, r.y + 14, 104, 24)
                    inset(scene, badge_r, "16392d", GREEN, 6)
                    mono(scene, badge_r.x + 10, badge_r.y + 16, "logos42 ✓", GREEN, 11)
                self._hits.append((r, "row", i))

        fy = y + h - 32
        scene.rect(x, fy, w, 32, "121f2d")
        scene.rect(x, fy, w, 1, RULE)
        hint = "Tab  Boot Timeline    V  Toggle Redaction    F12  X-Ray Seal"
        if self.tab == 1:
            hint = "Tab  Keyring    ↑/↓  Select Generation    Enter  Stage Boot Switch"
        mono(scene, x + 14, fy + 20, hint, MUTED, 11.5)
