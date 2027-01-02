"""VirtIO input for an explicit guest console keyboard."""
from capsule import TARGETS
from native import compile_object
from rv64 import ROOT

SOURCE = ROOT/"drivers/keyboard"
EXPORTS = {
    "bind": ("words",),
    "phase": ("u64", "u64", "u64"),
    "pci": ("u64", "u64"),
    "prepare": ("buffer", "u64"),
    "completion": ("u64", "u64", "u64", "u64"),
    "stroke": ("u64", "u64"),
}


def compile_keyboard(work, arch, *, quiet=False):
    return compile_object(SOURCE, work, "keyboard", EXPORTS,
                          TARGETS[arch][1]+"-unknown-linux-gnu", quiet=quiet)
