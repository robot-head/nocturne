"""Interactive Folio state over a persistent WorkspaceDoc.

Edits, undo and redo all move the causal clock forward. A received
history invalidates local inverse positions. No raw host paths are used.
"""
from collections import deque
from dataclasses import dataclass

from folio_view import limits, row_start, shift, visible
from wallet import RO, RW
from workspace_doc import Document


@dataclass(frozen=True, slots=True)
class Selection:
    anchor: int
    head: int

    @property
    def start(self):
        return min(self.anchor, self.head)

    @property
    def end(self):
        return max(self.anchor, self.head)


@dataclass(frozen=True, slots=True)
class Transaction:
    before: tuple
    after: tuple
    changes: tuple
    inverse: tuple
    old_tag: int
    new_tag: int


def _ranges(choices, length):
    merged = []
    for s in sorted(choices, key=lambda q: (q.start, q.end)):
        if type(s.anchor) is not int or type(s.head) is not int or s.start < 0 or s.end > length:
            raise IndexError("selection outside document")
        if merged and s.start <= merged[-1].end:
            last = merged.pop()
            merged.append(Selection(last.start, max(last.end, s.end)))
        else:
            merged.append(s)
    if not 1 <= len(merged) <= 256:
        raise ValueError("expected 1 to 256 disjoint selections")
    return tuple(merged)


class Editor:
    def __init__(self, document=None):
        self.document = document if document is not None else Document()
        self._observed = self.document.revision
        self._next = self._tag = self._saved = 0
        self._past = deque(maxlen=512)
        self._future = deque(maxlen=512)
        self.choices = (Selection(0, 0),)
        self._goals = None
        self.top = 0
        self.name = self._wallet = self._version = None

    @classmethod
    def open(cls, wallet, name, *, create=False):
        access = wallet.project(wallet.rights & RW, RW, RO)
        try:
            version = access.read_version(name)
        except FileNotFoundError:
            if not create:
                raise
            version = None
        editor = cls(Document(version.data.decode() if version is not None else ""))
        editor._wallet, editor.name, editor._version = access, name, version
        if version is None:
            editor._saved = -1
        return editor

    @property
    def tree(self):
        return self.document.tree

    @property
    def revision(self):
        return self.document.revision

    @property
    def dirty(self):
        return self.revision != self._observed or self._tag != self._saved

    @property
    def point(self):
        return self.choices[-1].head

    def _sync(self):
        if self._observed == self.revision:
            return
        self._observed = self.revision
        self._next += 1
        self._tag = self._next
        self._past.clear()
        self._future.clear()
        self._goals = None
        self.top = min(self.top, len(self.tree))
        end = min(self.point, len(self.tree))
        self.choices = (Selection(end, end),)

    def receive(self, message):
        changed = self.document.receive(message)
        self._sync()
        return changed

    def follow_move(self, name):
        """Retarget only the same Oxbow file, preserving revision and selection."""
        if (not self._wallet or not self._version
                or self._wallet.read_version(name) != self._version):
            raise OSError("The file changed during the move. Reopen it in Folio.")
        self.name = name

    def save(self, *, wallet=None, name=None):
        self._sync()
        if wallet is None and name is None:
            target, name, prior = self._wallet, self.name, self._version
            if target is None:
                raise PermissionError("save requires a directory and a file name")
        elif wallet is not None and name is not None:
            target, prior = wallet.project(wallet.rights & RW, RW, RO), None
        else:
            raise ValueError("save as requires both a directory and file name")
        version = target.save(name, b"".join(self.tree.parts()), prior)
        self._wallet, self.name, self._version = target, name, version
        self._saved = self._tag

    def select(self, anchor, head=None, *, add=False):
        self._sync()
        current = self.choices if add else ()
        self.choices = _ranges((*current, Selection(anchor, anchor if head is None else head)), len(self.tree))
        self._goals = None

    def selected(self):
        self._sync()
        return "\n".join(self.tree.text(s.start, s.end) for s in self.choices if s.start != s.end)

    def move(self, action, width, *, extend=False, page=10):
        self._sync()
        shifted = []
        delta = {"up": -1, "down": 1, "pageup": -page, "pagedown": page}.get(action)
        goals = []
        for i, s in enumerate(self.choices):
            head = s.head
            if delta is not None:
                goal = self._goals[i] if self._goals else head-row_start(self.tree, head, width)
                head = shift(self.tree, head, width, delta, goal)
                goals.append(goal)
            elif action in ("left", "right"):
                if not extend and s.start != s.end:
                    head = s.start if action == "left" else s.end
                else:
                    head = min(len(self.tree), max(0, head+(-1 if action == "left" else 1)))
            elif action in ("home", "end"):
                head = limits(self.tree, self.tree.position(head).line)[action == "end"]
            elif action in ("first", "last"):
                head = 0 if action == "first" else len(self.tree)
            else:
                raise ValueError("unknown movement")
            shifted.append(Selection(s.anchor if extend else head, head))
        self.choices = _ranges(shifted, len(self.tree))
        self._goals = goals if len(goals) == len(self.choices) else None

    def insert(self, value):
        self._sync()
        return self._replace(self.choices, value)

    def erase(self, *, backward=True):
        self._sync()
        expanded = []
        for s in self.choices:
            if s.anchor != s.head:
                expanded.append(s)
            elif backward:
                expanded.append(Selection(max(0, s.head-1), s.head))
            else:
                expanded.append(Selection(s.head, min(len(self.tree), s.head+1)))
        return self._replace(_ranges(expanded, len(self.tree)), "")

    def _replace(self, ranges, value):
        if type(value) is not str:
            raise TypeError("insertions must be text")
        changes, inverse, after, delta = [], [], [], 0
        for s in ranges:
            before = self.tree.text(s.start, s.end)
            offset = s.start+delta
            end = offset+len(value)
            if value != before:
                changes.append((s.start, len(before), value))
                inverse.append((offset, len(value), before))
            delta += len(value)-len(before)
            after.append(Selection(end, end))
        if not changes:
            self.choices = tuple(after)
            return False
        final = _ranges(after, len(self.tree)+delta)
        self.document.edit_many(changes)
        self._next += 1
        tx = Transaction(self.choices, final, tuple(changes), tuple(inverse), self._tag, self._next)
        self._past.append(tx)
        self._future.clear()
        self._finish(tx.after, tx.new_tag)
        return True

    def _finish(self, choices, tag):
        self.choices, self._tag, self._observed = choices, tag, self.revision
        self._goals = None
        self.top = min(self.top, len(self.tree))

    def undo(self, *, redo=False):
        self._sync()
        source, target = (self._future, self._past) if redo else (self._past, self._future)
        if not source:
            return False
        tx = source[-1]
        self.document.edit_many(tx.changes if redo else tx.inverse)
        target.append(source.pop())
        self._finish(tx.after if redo else tx.before, tx.new_tag if redo else tx.old_tag)
        return True

    def scroll(self, lines, width):
        self._sync()
        self.top = shift(self.tree, self.top, width, lines)

    def rows(self, width, height, *, reveal=False):
        self._sync()
        view = visible(self.tree, self.top, width, height)
        self.top = view[0].start
        if reveal and not any(row.contains(self.point) for row in view):
            n = 0 if self.point < self.top else 1-height
            self.top = shift(self.tree, self.point, width, n)
            view = visible(self.tree, self.top, width, height)
        return view
