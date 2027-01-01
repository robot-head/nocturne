"""Fresh evidence for a single generation switch, scoped to its closure."""
from dataclasses import asdict, dataclass
from types import MappingProxyType

from astral_manifest import NATIVE, check
import astral_policy
from astral_profile import satisfies
import logos
import policy_model
import proof_gate


@dataclass(frozen=True)
class Admission:
    # A live, local result. Reopening the ledger never rehydrates this object
    # from an installer's metadata or a user-provided serialized report.
    policies: object
    external: logos.Coverage
    solver: proof_gate.Audit
    contracts: object

    def summary(self):
        return dict(external=asdict(self.external), solver=asdict(self.solver),
                    contracts={k: asdict(v) for k, v in self.contracts.items()},
                    policies=[dict(root=p.root.hex(), model=p.model, slot=p.slot,
                                   arch=p.arch, text=p.text.hex(), preference=p.preference)
                              for p in self.policies.values()])


def admit(packages, policy, arch, checkpoint):
    # Check every signed file and repeat the ceiling check against both
    # principals before invoking the more expensive external checkers.
    grafts = {}
    for package in packages:
        checkpoint()
        item = package.manifest
        ceiling = policy & package.header.publisher.ceiling
        check(satisfies(ceiling, item.identity.cbom))
        check(item.arch is None or item.arch == arch)
        if item.kind == "graft":
            check(item.root not in grafts)
            grafts[item.root] = astral_policy.reproduce(package.tree, item, arch, ceiling, checkpoint)
        elif item.kind in NATIVE or item.kind == "wasm":
            raise PermissionError("no local model for this executable")
    if not grafts:
        return None
    checkpoint()
    calculus = proof_gate.replay_calculus()
    contracts = {}
    for model in sorted({p.model for p in grafts.values()}):
        checkpoint()
        contracts[model] = policy_model.replay(model)
    checkpoint()
    checked = logos.replay(checkpoint)
    checkpoint()
    return Admission(MappingProxyType(grafts), checked, calculus, MappingProxyType(contracts))
