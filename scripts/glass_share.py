"""Compositor-held borrows of a GlassTerm chart. Clients see only their viewport."""
from weakref import ref

from glass_art import MOON, TEAL, icon
from glass_chrome import MUTED, RULE, label, mono
from glass_manager import HEADER, Rect
from glass_plot import paint


class PlotHolder:
    def __init__(self, source, target, donor, host):
        anchor = getattr(host, "plot_anchor", lambda: None)()
        if not anchor:
            raise PermissionError("Drop a live plot on Folio or Lumen")
        self.source, self.target = source, target
        self.donor, self.host = ref(donor), ref(host)
        self.anchor = ref(anchor)
        self.grid = ref(donor.grid)
        self.chart = ref(donor.grid.table.chart)
        self.area = self.bounds = None

    def live(self, surfaces):
        for who in (self.source, self.target):
            if who.owner not in surfaces or surfaces[who.owner].identity != who:
                return False
        host, anchor, donor = self.host(), self.anchor(), self.donor()
        grid, chart = self.grid(), self.chart()
        return (host is not None and anchor is not None and host.plot_anchor() is anchor
                and donor is not None and grid is not None and donor.grid is grid
                and chart is not None and not grid.table.closed
                and grid.table.chart is chart and not grid.table.pending
                and grid.columns[grid.col] == chart.column)

    @property
    def revision(self):
        return self, self.grid().version

    def location(self, window):
        # Keep a complete minimum-size client above the plot. A small
        # pane can show only the provenance strip until it is expanded.
        room = window.h-HEADER-2-154
        if room < 34:
            return None
        height = min(380, room, max(190, window.h*2//5)) if room >= 189 else 34
        return Rect(2, window.h-2-height, window.w-4, height)

    def paint(self, scene, rect):
        grid = self.grid()
        self.bounds, self.area = rect, None
        x, y, w, h = rect.x, rect.y, rect.w, rect.h
        with scene.clip(x, y, w, h):
            scene.rect(x, y, w, h, "0c1520")
            scene.rect(x, y, w, 34, "122933")
            scene.rect(x, y, w, 1, "31616b")
            icon(scene, "terminal", x+13, y+8, 17, TEAL)
            label(scene, x+38, y+22, "GlassTerm", MOON, 13, 1)
            mono(scene, x+119, y+22, "Live plot" if h > 34 else "F11   Expand", TEAL, 11)
            icon(scene, "close", x+w-26, y+10, 14, MUTED)
            if h > 34:
                scene.rect(x+11, y+33, w-22, 1, RULE)
                field = Rect(x, y+34, w, h-34)
                self.area = paint(scene, field, grid.table, grid.row, True, band=grid.band, embedded=True)

    def click(self, rect, x, y):
        """Return True only for a hit on the trusted detach control."""
        if self.bounds != rect:
            return False
        if y < rect.y+34 and x >= rect.x+rect.w-38:
            return True
        if self.area and (row := self.area.pick(x, y)) is not None:
            grid = self.grid()
            grid._move(row, grid.col)
        return False
