"""Soft wrapping on demand. All offsets refer to Unicode scalar boundaries."""
from dataclasses import dataclass

from folio_metrics import LINES
from glass_spine import window


@dataclass(frozen=True, slots=True)
class Row:
    number: int
    start: int
    text: str
    continued: bool
    more: bool

    @property
    def end(self):
        return self.start+len(self.text)

    def contains(self, point):
        return self.start <= point and (point < self.end or point == self.end and not self.more)

    def point(self, column):
        return min(self.start+max(0, column), self.end)


def limits(tree, number):
    start = tree.position(number, LINES).scalar
    end = len(tree) if number == tree.summary.lines else tree.position(number+1, LINES).scalar-1
    return start, end


def _dimensions(width, rows):
    if (type(width) is not int or not 1 <= width <= 4096 or type(rows) is not int
            or not 1 <= rows <= 4096 or (width+1)*rows > 1 << 20):
        raise ValueError("viewport exceeds its text budget")


def _last(length, width):
    return max(0, length-1)//width


def row_start(tree, point, width):
    """The final caret belongs to the preceding row on exact-width lines."""
    _dimensions(width, 1)
    pos = tree.position(point)
    column = pos.column
    if column and column % width == 0 and (point == len(tree) or tree.text(point, point+1) == "\n"):
        column -= 1
    return point-pos.column+column//width*width


def visible(tree, top, width, rows):
    _dimensions(width, rows)
    start = row_start(tree, top, width)
    pos = tree.position(start)
    # One bounded read even for a single line spanning many gigabytes.
    chunk = tree.text(start, min(len(tree), start+(width+1)*rows+1))
    at, out = 0, []
    for number in window(tree.summary.lines+1, pos.line, rows):
        end = chunk.find("\n", at)
        if end < 0:
            end = len(chunk)
        continued = number == pos.line and pos.column > 0
        while True:
            stop = min(at+width, end)
            out.append(Row(number, start+at, chunk[at:stop], continued, stop < end))
            if len(out) == rows:
                return tuple(out)
            if stop == end:
                at = stop+1
                break
            at, continued = stop, True
    return tuple(out)


def shift(tree, point, width, distance, goal=0):
    """Jump across wrapping without forcing all the earlier visual rows."""
    _dimensions(width, 1)
    if type(distance) is not int or abs(distance) > 4096 or type(goal) is not int or goal < 0:
        raise ValueError("invalid viewport displacement")
    pos = tree.position(row_start(tree, point, width))
    line, n = pos.line, pos.column//width+distance
    start, end = limits(tree, line)
    while n < 0 and line:
        line -= 1
        start, end = limits(tree, line)
        n += _last(end-start, width)+1
    while n > _last(end-start, width) and line < tree.summary.lines:
        n -= _last(end-start, width)+1
        line += 1
        start, end = limits(tree, line)
    n = min(max(n, 0), _last(end-start, width))
    first = start+n*width
    return min(end, first+min(goal, width if first+width >= end else width-1))
