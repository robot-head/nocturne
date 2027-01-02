"""A bounded US keyboard map shared by the seat and the read-only guest keymap."""
from struct import pack
from threading import Lock
from time import monotonic_ns

CODES = {
    "escape": (1, "Escape"), "backspace": (14, "BackSpace"), "tab": (15, "Tab"),
    "return": (28, "Return"), " ": (57, "space"), "delete": (111, "Delete"),
    "home": (102, "Home"), "up": (103, "Up"), "pageup": (104, "Prior"),
    "left": (105, "Left"), "right": (106, "Right"), "end": (107, "End"),
    "down": (108, "Down"), "pagedown": (109, "Next"),
}
for start, row in ((16, "qwertyuiop"), (30, "asdfghjkl"), (44, "zxcvbnm")):
    for code, symbol in enumerate(row, start):
        CODES[symbol] = (code, symbol, symbol.upper())
for code, symbol in enumerate("1234567890", 2):
    CODES[symbol] = (code, symbol, ("exclam", "at", "numbersign", "dollar", "percent",
                                   "asciicircum", "ampersand", "asterisk",
                                   "parenleft", "parenright")[code-2])
CODES.update({
    "-": (12, "minus", "underscore"), "=": (13, "equal", "plus"),
    "[": (26, "bracketleft", "braceleft"), "]": (27, "bracketright", "braceright"),
    ";": (39, "semicolon", "colon"), "'": (40, "apostrophe", "quotedbl"),
    "`": (41, "grave", "asciitilde"), "\\": (43, "backslash", "bar"),
    ",": (51, "comma", "less"), ".": (52, "period", "greater"), "/": (53, "slash", "question"),
})


def keymap():
    """An XKB v1 map with no external includes, layouts or host configuration."""
    codes, symbols = [], []
    for code, *levels in sorted(CODES.values()):
        name = f"<K{code:03d}>"
        codes.append(f"    {name} = {code+8};")
        kind = "TWO_LEVEL" if len(levels) == 2 else "ONE_LEVEL"
        symbols.append(f'    key {name} {{ type="{kind}", [{", ".join(levels)}] }};')
    rows = [
        "xkb_keymap {",
        '  xkb_keycodes "nocturne" { minimum=8; maximum=255;', *codes, "  };",
        '  xkb_types "nocturne" {',
        '    type "ONE_LEVEL" { modifiers=None; };',
        '    type "TWO_LEVEL" { modifiers=Shift; map[Shift]=Level2; };',
        "  };",
        '  xkb_compatibility "nocturne" {};',
        '  xkb_symbols "nocturne" {', *symbols, "  };",
        "};", "",
    ]
    return "\n".join(rows).encode("ascii")+b"\0"


class Seat:
    """Focus revocation discards queued input. The guest never polls SDL."""
    def __init__(self):
        self.guard = Lock()
        self.focused = self.closed = False
        self.queue = []

    def _emit(self, tag, a=0, b=0, payload=b""):
        if self.closed:
            return
        if tag == 3 and self.queue and self.queue[-1][0] == 3:
            self.queue.pop()
        if len(self.queue) >= 64:
            # Release held keys/buttons and require fresh focus.
            self.queue.clear()
            self.focused = False
            tag, a, b, payload = 2, 0, 0, b""
        tick = (monotonic_ns()//1_000_000) & 0xffffffff
        self.queue.append(pack("<4I", tag, tick, a, b & 0xffffffff)+payload)

    def focus(self, active):
        with self.guard:
            if self.focused != active:
                if not active:
                    self.queue.clear()
                self.focused = active
                self._emit(2, int(active))

    def key(self, key, ctrl=False, shift=False):
        with self.guard:
            if self.focused and key in CODES:
                self._emit(6, CODES[key][0], int(shift) | (int(ctrl) << 2))

    def paste(self, payload):
        with self.guard:
            if not self.focused or self.closed:
                return
            if not 1 <= len(payload) <= 4096 or b"\0" in payload:
                raise ValueError("invalid Wayland text")
            payload.decode("utf-8")
            self._emit(8, len(payload), 0, payload)

    def motion(self, x, y):
        with self.guard:
            if self.focused and 0 <= x < 2048 and 0 <= y < 2048:
                self._emit(3, x, y)

    def leave(self):
        with self.guard:
            if self.focused:
                self._emit(7)

    def button(self, down):
        with self.guard:
            if self.focused:
                self._emit(4, 272, int(down))

    def scroll(self, amount):
        with self.guard:
            if self.focused and amount:
                self._emit(5, 0, max(-100, min(100, amount)))

    def take(self):
        with self.guard:
            data = b"".join(self.queue)
            self.queue.clear()
            return data, self.closed

    def stop(self):
        with self.guard:
            self.closed = True
