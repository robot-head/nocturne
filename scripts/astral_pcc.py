"""Fresh evidence for a single generation switch, scoped to its closure."""
from dataclasses import asdict, dataclass
from types import MappingProxyType

from astral_manifest import NATIVE, check
import astral_machine
import astral_policy
from astral_profile import satisfies
import logos
import policy_model
import proof_gate
import proof_closure


@dataclass(frozen=True)
class Admission:
    # A live, local result. Reopening the ledger never rehydrates this object
    # from an installer's metadata or a user-provided serialized report.
    policies: object
    external: logos.Coverage | None
    solver: proof_closure.Certificate
    guests: object
    contracts: object
    machine: astral_machine.Machine | None = None

    def summary(self):
        from astral_wasm import describe
        return dict(external=asdict(self.external) if self.external else None,
                    machine=self.machine.summary() if self.machine else None,
                    solver=asdict(self.solver.audit), solver_closure=asdict(self.solver.closure),
                    guests=[describe(root, ready) for root, ready in self.guests.items()],
                    contracts={k: asdict(v) for k, v in self.contracts.items()},
                    policies=[dict(root=p.root.hex(), model=p.model, slot=p.slot,
                                   arch=p.arch, text=p.text.hex(), preference=p.preference)
                              for p in self.policies.values()])


def admit(packages, policy, arch, checkpoint):
    # Check every signed file and repeat the ceiling check against both
    # principals before invoking the more expensive external checkers.
    from astral_wasm import prepare, request
    grafts, tasks = {}, {}
    machine = None
    for package in packages:
        checkpoint()
        item = package.manifest
        ceiling = policy & package.header.publisher.ceiling
        check(satisfies(ceiling, item.identity.cbom))
        check(item.arch is None or item.arch == arch)
        if item.kind == "sysroot":
            raise PermissionError("read-only development inputs cannot enter a system profile")
        if item.kind == "graft":
            check(item.root not in grafts)
            grafts[item.root] = astral_policy.reproduce(package.tree, item, arch, ceiling, checkpoint)
        elif item.kind == "wasm":
            check(item.root not in tasks and len(tasks) < 32)
            tasks[item.root] = request(package.tree, item, arch, checkpoint)
        elif item.kind == "kernel" and item.model == astral_machine.MODEL:
            check(len(packages) == 1, "a machine must be the sole root of a system profile")
            machine = astral_machine.reproduce(package, arch, ceiling, checkpoint)
        elif item.kind in NATIVE:
            raise PermissionError("no local model for this executable")
    if not grafts and not tasks and machine is None:
        return None
    checkpoint()
    guests = prepare(tasks, checkpoint)
    calculus = proof_closure.certify("Astral", proof_gate.ASTRAL)
    contracts = {}
    for model in sorted({p.model for p in grafts.values()}):
        checkpoint()
        contracts[model] = policy_model.replay(model)
    checkpoint()
    checked = logos.replay(checkpoint) if grafts else None
    checkpoint()
    return Admission(MappingProxyType(grafts), checked, calculus, guests, MappingProxyType(contracts), machine)
