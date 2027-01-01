"""Keep the donated geometry table alive across frames for one DOM."""
from functools import lru_cache
from struct import Struct, unpack_from

import local_library
from lumen_dom import Invalid

CANDIDATE = Struct("<8Q")
SLOT = Struct("<9Q")


@lru_cache(maxsize=1)
def engine():
    return local_library.load("lumen/reflow", "reflow", {"commit": ("words", "word_buffer")},
                              ("lumen/boxes",))


class Boxes:
    def __init__(self):
        self._data = bytearray()
        self._head = None

    def publish(self, head, geometry):
        n = len(head.rows)
        if len(geometry) != n or self._head and (self._head._owner is not head._owner
                                                or head.generation < self._head.generation):
            raise Invalid()
        candidate = bytearray(CANDIDATE.size*n)
        for i, (row, rect) in enumerate(zip(head.rows, geometry, strict=True)):
            if len(rect) != 4 or any(type(v) is not int or not 0 <= v <= 1 << 22 for v in rect):
                raise Invalid()
            CANDIDATE.pack_into(candidate, i*CANDIDATE.size, head.arena, head.generation,
                                i+1, row.parent, *rect)
        cells = self._data if len(self._data) == n*SLOT.size else bytearray(n*SLOT.size)
        changed = engine().call("commit", bytes(candidate), cells)
        if not changed:
            raise Invalid()
        self._head, self._data = head, cells
        return changed-1

    def read(self, ref):
        if self._head is None:
            raise Invalid()
        self._head.get(ref)
        record = SLOT.unpack_from(self._data, (ref.slot-1)*SLOT.size)
        return record[4:8]

    def dirty(self):
        return tuple(i+1 for i in range(len(self._data)//SLOT.size)
                     if unpack_from("<Q", self._data, i*SLOT.size+CANDIDATE.size)[0])
