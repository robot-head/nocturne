// Only these four contiguous, non-RAM DRHD pages can enter the board
// root. The Vesper port uses the same window at virtual 0x09008000.
#pragma once
#include <stdint.h>

#define VTD_UNITS 4
#define VTD_BASE  0xfed90000UL
#define VTD_VA    0x09008000UL
extern uintptr_t nvme_remapper;
extern uint64_t vtd_mask;
struct slice;
void vtd_discover(const struct slice *data, uint64_t count);

static inline unsigned unit_bit(uintptr_t base) {
    if (base < VTD_BASE || base >= VTD_BASE+4096*VTD_UNITS || (base & 4095))
        return 0;
    return 1u << ((base-VTD_BASE) >> 12);
}
