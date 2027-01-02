"""Construct a new typed filter only for a replayable GlassTerm prompt."""
from dataclasses import dataclass

from conduit_plot import brush
from vesh_plan import Compiler, Pipeline
from vesh_syntax import Kind, parse


@dataclass(frozen=True, slots=True)
class Band:
    top: int
    bottom: int
    limits: tuple | None

    @classmethod
    def select(cls, area, start, end):
        field, e = area.field, area.extent
        # Keep the complete vertical footprints of both selected pixels.
        lo, hi = sorted(max(0, min(field.h-1, n-field.y)) for n in (start, end))
        top = lo*65535//field.h
        bottom = ((hi+1)*65535+field.h-1)//field.h
        return cls(top, bottom, brush(e.low, e.high, top, bottom))


def filtered(runtime, table, band):
    source = table.command
    if not source or table.closed or table.pending or not table.chart:
        raise ValueError("A visible, completed pipeline is required")
    if not band.limits:
        raise ValueError("Select a band containing a numeric value")
    raw = source.encode("utf-8")
    plan = Compiler(runtime.wallet, runtime.bindings).compile(source)
    if len(plan.body) != 1 or not isinstance(plan.body[0], Pipeline):
        raise ValueError("Select a single read-only pipeline")
    pipe = plan.body[0]
    if pipe.effects or pipe.write or pipe.output != table.layout:
        raise ValueError("A read-only pipeline with the same fields is required")
    field = table.layout.names[table.chart.column]
    low, high = band.limits
    args = {"field": field, "ge": low}
    suffix = f" |>> vrel --field=@{field} --ge={low}"
    if high < (1 << 64)-1:
        suffix += f" --lt={high+1}"
        args["lt"] = high+1
    # A read redirect belongs after the entire pipeline. Vesh reports
    # byte offsets, even for non-ASCII string literals and paths.
    pipeline, = parse(source).children
    cut = next((part.offset for part in pipeline.children if part.kind == Kind.REDIR), len(raw))
    command = raw[:cut].decode().rstrip()+suffix
    if cut != len(raw):
        command += " "+raw[cut:].decode()
    updated = Compiler(runtime.wallet, runtime.bindings).compile(command)
    new, = updated.body
    if (not isinstance(new, Pipeline) or new.effects or new.write or new.read != pipe.read
            or new.output != pipe.output or new.stages[:-1] != pipe.stages
            or new.stages[-1].name != "vrel" or new.stages[-1].args != args):
        raise ValueError("The filtered pipeline changed the source or schema")
    return command
