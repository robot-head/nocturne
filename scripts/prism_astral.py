"""Prism commands under a single attenuated StoreAdmin grant."""
from subprocess import SubprocessError

from prism_schema import CliDiag
from prism_stream import Stream, encode


def command(store, runtime, stage, source, run):
    action = stage.args["arg_action"]
    check = run.task.check
    try:
        if stage.name == "try":
            label = stage.args.get("arg_layer")
            if action == "list":
                return Stream.raw(encode(dict(layers=sorted(runtime.layers))))
            if action != "preview":
                return runtime._manage(action, {"layer": label}, stage.offset)
            result = store.activate(label, preview=True, checkpoint=check)
        else:
            target = stage.args.get("arg_target", "current")
            if action == "import":
                item, added = store.stage(source.data, checkpoint=check)
                result = dict(item.summary(), added=added)
            elif action == "status":
                result = store.status()
            elif action == "list":
                rows = []
                for i in range(len(store.rows)):
                    check()
                    rows.append(encode(store.package(i+1).summary()))
                return Stream.raw(b"".join(rows))
            elif action == "inspect":
                result = store.package(target).summary()
            elif action == "verify":
                item = store.package(target)
                item.tree.verify(check)
                item.manifest.verify_files(item.tree, check)
                result = dict(item.summary(), content_verified=True)
            elif action == "closure":
                result = dict(packages=[p.summary() for p in store.selection(target)])
            elif action in ("switch", "rollback"):
                result = store.activate(target if action == "switch" else None, checkpoint=check)
            else:
                raise CliDiag("E_FLAG", stage.offset, "unknown store command")
        return Stream.raw(encode(result))
    except SubprocessError:
        raise CliDiag("E_AUDIT", stage.offset, "local checker did not complete") from None
