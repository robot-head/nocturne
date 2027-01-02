// The A/B profile is restricted to a private OVMF variable store.
// Require the launcher marker before accessing variable services or
// the QEMU IB700. The ordinary removable-media path needs neither.
#pragma once
#include "efi.h"

static inline uint8_t next_byte(void) {
    uint8_t b;
    __asm__ volatile("inb %%dx, %%al" : "=a"(b) : "d"(0x511));
    return b;
}

static inline void select_file(uint16_t id) {
    __asm__ volatile("outw %%ax, %%dx" :: "a"(id), "d"(0x510));
}

static inline uint32_t big_endian(unsigned n) {
    uint32_t value = 0;
    while (n--) value = (value << 8) | next_byte();
    return value;
}

static inline int virtual_slots(void) {
    static const char name[56] = "opt/nocturne/slots";
    select_file(0);
    if (big_endian(4) != 0x51454d55) return 0; // QEMU
    select_file(0x19);
    unsigned count = big_endian(4);
    if (count > 1024) return 0;
    while (count--) {
        unsigned size = big_endian(4);
        uint16_t id = big_endian(2);
        int match = big_endian(2) == 0;
        for (unsigned i = 0; i < sizeof(name); ++i) {
            if (next_byte() != name[i]) match = 0;
        }
        if (match && size == 8 && id >= 0x20) {
            select_file(id);
            return big_endian(4) == 0x4e4f4354 && big_endian(4) == 0x41423031;
        }
    }
    return 0;
}

// Fixed 8.3 name, independent of the contents of the package tree.
static inline void generation_path(uint16_t *dest, unsigned gen, int executable) {
    static const uint16_t app[] = u"\\EFI\\NOCTURNE\\GEN-0000.EFI";
    for (size_t i = 0; i < sizeof(app)/2; ++i) dest[i] = app[i];
    for (unsigned i = 0; i < 4; ++i) {
        dest[21-i] = '0' + gen%10;
        gen /= 10;
    }
    if (!executable) {
        dest[23] = 'B';
        dest[24] = 'I';
        dest[25] = 'N';
    }
}
#define SLOT_UNITS 27
_Static_assert(sizeof(u"\\EFI\\NOCTURNE\\GEN-0000.EFI") == SLOT_UNITS*2, "slot path");

struct slot {
    uint8_t magic[8];
    uint16_t generation;
    uint8_t trial, reserved[5];
} __attribute__((packed));
_Static_assert(sizeof(struct slot) == 16, "slot option size");
