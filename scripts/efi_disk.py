"""A deterministic disk with one read-only-at-boot FAT16 EFI partition.

The fixed profile fits 8,167 clusters. Use an MBR for the standard launcher
or wrap this partition in GPT for an A/B trial. Neither path needs loop devices.
"""
import struct

SECTOR = 512
FIRST = 2048
SECTORS = 32768
FAT_SECTORS = 32
ROOT_ENTRIES = 512
CLUSTER = 4*SECTOR
FAT = (FIRST+1)*SECTOR
ROOT = FAT+2*FAT_SECTORS*SECTOR
DATA = ROOT+32*ROOT_ENTRIES
DISK = (FIRST+SECTORS)*SECTOR
LIMIT = (DISK-DATA)//CLUSTER+2


def assemble(loader, board):
    if not 0 < len(loader) <= 48*1024 or len(board) != 0x540000:
        raise ValueError("invalid firmware inputs")
    return _fat16(loader, [(b"NOCTURNEBIN", board)])


def _fat16(loader, files):
    """Pack the boot app and the internal, fixed-name Nocturne files."""
    if not 0 < len(loader) <= 48*1024 or not 1 <= len(files) <= 4:
        raise ValueError("invalid EFI directory")
    disk = bytearray(DISK)
    # The firmware uses LBA. Use saturated CHS values for the ESP.
    struct.pack_into("<I", disk, 440, 0x4e4f4354)
    struct.pack_into("<B3sB3sII", disk, 446, 0, b"\xfe\xff\xff", 0xef,
                     b"\xfe\xff\xff", FIRST, SECTORS)
    disk[510:512] = b"\x55\xaa"
    boot = FIRST*SECTOR
    struct.pack_into("<3s8sHBHBHHBHHHII", disk, boot, b"\xeb\x3c\x90", b"NOCTURNE",
                     SECTOR, CLUSTER//SECTOR, 1, 2, ROOT_ENTRIES, SECTORS, 0xf8,
                     FAT_SECTORS, 63, 255, FIRST, 0)
    struct.pack_into("<BBBI11s8s", disk, boot+36, 0x80, 0, 0x29, 0x4e4f4354,
                     b"NOCTURNE   ", b"FAT16   ")
    disk[boot+510:boot+512] = b"\x55\xaa"
    struct.pack_into("<HH", disk, FAT, 0xfff8, 0xffff)

    def offset(cluster):
        return DATA+(cluster-2)*CLUSTER

    def entry(parent, index, name, start, length=0):
        base = ROOT if not parent else offset(parent)
        if len(name) != 11 or not 2 <= start < LIMIT and start != 0:
            raise ValueError("bad EFI directory entry")
        attr = 0x20 if length else 0x10
        # FAT epoch, 1980-01-01. No host path or file timestamp.
        struct.pack_into("<11sBBB7HI", disk, base+32*index, name, attr, 0, 0,
                         0, 33, 33, 0, 0, 33, start, length)

    def chain(start, data):
        stop = start+(len(data)+CLUSTER-1)//CLUSTER
        if stop > LIMIT:
            raise ValueError("EFI partition full")
        for cluster in range(start, stop):
            struct.pack_into("<H", disk, FAT+2*cluster, cluster+1 if cluster+1 < stop else 0xffff)
        disk[offset(start):offset(start)+len(data)] = data
        return stop

    for cluster, parent, index, name in ((2, 0, 0, b"EFI        "), (3, 2, 2, b"BOOT       "),
                                         (4, 2, 3, b"NOCTURNE   ")):
        chain(cluster, bytes(CLUSTER))
        entry(parent, index, name, cluster)
        entry(cluster, 0, b".          ", cluster)
        entry(cluster, 1, b"..         ", parent)
    entry(3, 2, b"BOOTX64 EFI", 5, len(loader))
    first = chain(5, loader)
    for index, (name, raw) in enumerate(files, 2):
        if not raw:
            raise ValueError("empty boot file")
        entry(4, index, name, first, len(raw))
        first = chain(first, raw)
    mirror = FAT+FAT_SECTORS*SECTOR
    disk[mirror:ROOT] = disk[FAT:mirror]
    return bytes(disk)
