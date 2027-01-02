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

# The Nucleus checks the same descriptor independently at boot. Its
# interpretation as an ELF layout is restricted to the reflected peer.
STATIC_ELF = 1 << 63
LOW = 1 << 62
DYNAMIC_ELF = 1 << 62


def peer_base(word):
    return 0 if word >> 62 == 3 else ENTRY


def valid_peer(word, entry, *, rv64=False, arm16=False):
    if type(word) is not int or type(entry) is not int or not 0 < word < 1 << 64:
        return False
    if word <= MAX_TEXT:
        return entry == 0 or ENTRY <= entry < ENTRY + word
    if word >> 62 == 1:
        # The launch PC is in the interpreter. Subsequent reflected
        # calls can also come from the relocated program at 5 MiB.
        start = (word >> 20 & 63)*PAGE
        end = word & 0xfffff
        write = (word >> 26 & 255)*PAGE
        code = (word >> 52 & 15)*PAGE
        limit = word >> 34 & 0x3ffff
        data = (word >> 56 & 63)*PAGE
        return (start <= entry-ENTRY < end <= write and code < limit <= data
                and (not arm16 or (start | write | code | data) % 16384 == 0))
    if not word & STATIC_ELF or not entry or word & LOW and not rv64 or word >> 39 & 0x7fffff:
        return False
    base = peer_base(word)
    start = (word >> 21 & 511)*PAGE
    end = word & 0x1fffff
    write = (word >> 30 & 511)*PAGE
    return ((0 if base else 0x10000) <= start <= entry-base < end <= write < PAYLOAD
            and (not arm16 or (start | write) % 16384 == 0))
