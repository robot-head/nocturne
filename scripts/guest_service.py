"""Bind a checked, frame-local Vesh reduction into the second guest capsule."""
from contextlib import contextmanager
import shutil
from string import Template
from pathlib import Path
from tempfile import TemporaryDirectory

from prism_schema import CliDiag
from rv64 import ROOT
from vesh_build import generate, plan

WORKER = ROOT/"services/vesh/worker"


def reduction(text):
    pipe = plan(text)
    args = pipe.stages[-1].args
    if "sum" not in args and "count" not in args:
        raise CliDiag("E_BUILD", pipe.stages[-1].offset, "the guest service requires a count or sum")
    return pipe


@contextmanager
def worker(pipe):
    # The generated package sits at the same depth as services/vesh/worker.
    # Its only system interface is the existing scalar endpoint.
    directory = ROOT/"build"
    directory.mkdir(mode=0o700, exist_ok=True)
    with TemporaryDirectory(dir=directory) as temp:
        root = Path(temp)
        generate(pipe, root/"pipeline", guest=True)
        args = pipe.stages[-1].args
        fields = int("count" in args) | (int("sum" in args) << 1)
        template = Template((WORKER/"reducer.ves.in").read_text())
        target = root/"worker"
        (target/"src").mkdir(parents=True)
        (target/"src/lib.ves").write_text(template.substitute(fields=fields))
        dependency = '"@nocturne/compiled-pipeline" = { version = "^0.1", path = "../pipeline" }\n'
        manifest = (WORKER/"Loom.toml").read_text()
        (target/"Loom.toml").write_text(manifest.replace("[dependencies]\n",
                                                       "[dependencies]\n"+dependency))
        shutil.copytree(WORKER/"sys", target/"sys")
        yield target
