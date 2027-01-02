"""Bind service methods to the explicit grants of a single session."""
import os
from subprocess import SubprocessError

from prism_schema import CliDiag
from prism_stream import Stream, encode
from wallet import Right


class Services:
    def __init__(self, stack, args):
        self.store = self.vault = self.grafts = self.network = self.devbox = None
        if any(getattr(args, key, None) for key in ("net_origin", "local_origin", "http3",
                                                   "credential_url", "allow_frame")):
            from lumen_network import bind
            self.network = bind(args)
        if args.store:
            from astral_store import Store
            self.store = stack.enter_context(Store(args.store))
        if getattr(args, "grafts", None):
            from astral_store import Store
            from graft_service import Tenant
            bound = self.store if self.store and os.path.samefile(args.grafts, args.store) else None
            self.grafts = Tenant(bound or stack.enter_context(Store(args.grafts)))
        if args.vault:
            from prism_vault import Vault
            self.vault = stack.enter_context(Vault(args.vault))
        if getattr(args, "devbox", None):
            from astral_store import Store
            from crucible_linux import Devbox
            project, path, kernel = args.devbox
            store = self.store if self.store and os.path.samefile(path, args.store) else None
            if not store and self.grafts and os.path.samefile(path, args.grafts):
                store = self.grafts.store
            self.devbox = Devbox.open(store or stack.enter_context(Store(path)), project, kernel,
                                      stage2=getattr(args, "devbox_stage2", False))

    def facts(self):
        result = {"packages": len(self.store.rows)} if self.store else {}
        if self.grafts:
            result["policies"] = tuple(self.grafts.live())
        return result

    def dispatch(self, runtime, stage, source, run):
        args = stage.args
        if stage.name in ("net-cap", "fetch") and self.network and stage.wallet.rights == Right.NETWORK:
            from lumen_origin import Denied
            try:
                if stage.name == "net-cap":
                    return Stream.raw(encode(self.network.inspect(args.get("origin"))))
                return Stream.raw(self.network.fetch(args["arg_url"], token=args.get("token"),
                                                     check=run.task.check))
            except Denied:
                raise CliDiag("E_NETWORK", stage.offset, "network request declined") from None
        if stage.name in ("astral", "try") and self.store and stage.wallet.rights == Right.STORE:
            from prism_astral import command
            return command(self.store, runtime, stage, source, run)
        if stage.name == "graft" and self.grafts and stage.wallet.rights == Right.GRAFT:
            try:
                receipt = self.grafts.install(args["slot"], source.data, run.task.check)
            except SubprocessError:
                raise CliDiag("E_AUDIT", stage.offset, "policy replay did not complete") from None
            return Stream.raw(encode(receipt))
        if stage.name == "vault" and self.vault and stage.wallet.rights == Right.KEY:
            return Stream.raw(self.vault.run(args["action"], args["key"],
                                             source.data if source else b"", stage.offset))
        raise CliDiag("E_CAP_DENIED", stage.offset, "service is not bound to this session")
