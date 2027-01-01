"""Read-only Lean preview and local, source-bound Logos replay for Lense."""
from dataclasses import dataclass
from pathlib import Path
import re
import tempfile

from blake3 import blake3

from atelier_machine import run, snapshot
from policy_model import CORRECT, PREFERENCE, PROOFS, TERMINATION, WITNESSES, source
from proof_closure import Certificate, certify
from rv64 import require

ROOTS = (TERMINATION, *CORRECT.values(), *WITNESSES.values())


@dataclass(frozen=True, slots=True)
class Extraction:
    source: str
    digest: str
    handlers: bool
    obligations: tuple[str, ...]
    model: str


@dataclass(frozen=True, slots=True)
class Replay:
    source: str
    model: str
    proofs: str
    certificate: Certificate


def extract(data):
    """Display a Vesper extraction without interpreting the result as commands."""
    revision = snapshot(data)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp)/"entry.ves"
        src.write_bytes(data)
        raw = run(tmp, "emit", "--emit", "lean", src.name)
        require(src.read_bytes() == data, "source changed during extraction")
    model = raw.decode("utf-8")
    require("namespace «Vesper»" in model and "end «Vesper»" in model, "unrecognized extraction")
    obligations = tuple(line for line in model.splitlines() if
                        re.search(r"^def «[^»]+\$(?:admissible|contract)»", line) or
                        ("$fuel" in line and "def " in line))
    return Extraction(revision, blake3(raw).hexdigest(), "«HandlerCPS»" in model, obligations, model)


def replay(data):
    # Never accept Lean, proof terms or an assertion of success from an
    # editor buffer. Regenerate a recognized model and run the local proofs.
    require(type(data) is bytes and any(data == source(m) for m in PREFERENCE),
            "no trusted proof bundle for this revision")
    view = extract(data)
    proof = PROOFS.read_bytes()
    trusted = view.model.encode()+b"\n"+proof
    certificate = certify("LensePolicy", ROOTS, source_text=trusted)
    require("sorryAx" not in certificate.audit.axioms and
            certificate.audit.theorems == tuple(sorted(ROOTS)) and
            certificate.closure.controls == 42 and certificate.closure.roots == ROOTS,
            "incomplete policy evidence")
    require(proof == PROOFS.read_bytes() and any(data == source(m) for m in PREFERENCE),
            "policy inputs changed during verification")
    return Replay(view.source, view.digest, blake3(proof).hexdigest(), certificate)
