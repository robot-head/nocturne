"""One-way Vesh delegation to a pinned guest. No path or program on the host."""
from contextlib import nullcontext
from subprocess import SubprocessError

from aegis_vm import MAX_IO
from linux_project import Project
from prism_columns import Batch
from prism_schema import CliDiag
from prism_stream import Stream
from vesh_plan import LINUX_LINES


def batches(data, check):
    rows, offset, line = [], 0, 1
    while offset < len(data):
        check()
        end = data.find(b"\n", offset)
        if end == -1:
            end = len(data)
        rows.append(dict(line=line, offset=offset, text=data[offset:end].decode()))
        offset, line = end+1, line+1
        if len(rows) == LINUX_LINES.capacity():
            yield Batch.from_rows(LINUX_LINES, rows)
            rows = []
    if rows:
        yield Batch.from_rows(LINUX_LINES, rows)


def execute(devbox, stage, source, run, directory):
    check = run.task.check
    if len(source.data) > MAX_IO:
        raise CliDiag("E_LIMIT", stage.offset, "guest input exceeds 1 MiB")
    source.checked_legacy()
    ctx = Project(run.mount, directory) if directory else nullcontext()
    with ctx as project:
        try:
            result = devbox.execute(stage.args["argv"], stdin=source.data, project=project,
                                    checkpoint=check)
        except TimeoutError:
            raise CliDiag("E_TIMEOUT", stage.offset, "guest wall time exceeded") from None
        except SubprocessError:
            raise CliDiag("E_LINUX", stage.offset, "guest could not be started") from None
        if result.status:
            from linux_diag import diagnostic
            issue = diagnostic(project, result)
            if issue is not None:
                raise issue
            raise CliDiag("E_LINUX", stage.offset, f"guest exited with status {result.status}")
        output = Stream.raw(result.stdout).checked_legacy()
        if stage.output == LINUX_LINES:
            return Stream(LINUX_LINES, batches(output.data, check))
        return output
