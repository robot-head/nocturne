"""Bind service methods to the explicit grants of a single session."""
from prism_schema import CliDiag
from prism_stream import Stream
from wallet import Right


class Services:
    def __init__(self, stack, args):
        self.store = self.vault = None
        if args.store:
            from astral_store import Store
            self.store = stack.enter_context(Store(args.store))
        if args.vault:
            from prism_vault import Vault
            self.vault = stack.enter_context(Vault(args.vault))

    def facts(self):
        return {"packages": len(self.store.rows)} if self.store else {}

    def dispatch(self, runtime, stage, source, run):
        args = stage.args
        if stage.name in ("astral", "try") and self.store and stage.wallet.rights == Right.STORE:
            from prism_astral import command
            return command(self.store, runtime, stage, source, run)
        if stage.name == "vault" and self.vault and stage.wallet.rights == Right.KEY:
            return Stream.raw(self.vault.run(args["action"], args["key"],
                                             source.data if source else b"", stage.offset))
        raise CliDiag("E_CAP_DENIED", stage.offset, "service is not bound to this session")
