"""Flat payload extents shared by the board linkers and the ELF packer."""
PAGE = 4096
ENTRY = 0x400000
MAX_TEXT = 256 * PAGE
CONSTANTS = ENTRY + MAX_TEXT
PRIVATE = CONSTANTS + 32 * PAGE
PAYLOAD = PRIVATE + 32 * PAGE - ENTRY
WINDOW = ENTRY + 384 * PAGE
PEER = 2 << 20
STACK_TOP = ENTRY + PEER


def load_size(size, capsule, peer):
    if not capsule:
        return not peer and 0 < size <= PAGE
    return size == PAYLOAD + (PEER if peer else 0)
