// Map physical ACPI table addresses to short-lived, bounded Vesper borrows.
// Runs once in the firmware identity map after ExitBootServices.
#include "../abi/slice.h"
#include "vtd.h"
#include <stddef.h>

extern uint64_t vesper_boot_uefi(const struct slice *, uint64_t, const struct slice *);
extern uint64_t vesper_boot_covers(const struct slice *, uint64_t, uint64_t, uint64_t, uint64_t);
extern uint64_t vesper_boot_acpi(const struct slice *, uint64_t);
extern uint64_t vesper_boot_ecam(const struct slice *, uint64_t, uint64_t);
extern uint64_t vesper_boot_remappers(const struct slice *, uint64_t, const struct slice *);
extern void put_byte(uint64_t);

struct memory {
    const uint8_t *map;
    size_t size, stride;
};

static uint8_t extents[1024 * 24];

// The only storage endpoint of this board profile is segment 0, 00:05.0.
// A discovered page confers no permission to modify device state.
uintptr_t nvme_config;
uintptr_t nvme_remapper;
uint64_t vtd_mask;

// This runs once, before the firmware identity map is discarded. Neither
// the mask nor the owner is published on an invalid route.
void vtd_discover(const struct slice *data, uint64_t count) {
    uintptr_t bases[VTD_UNITS];
    VIEW(units, bases);
    uintptr_t owner = vesper_boot_remappers(data, 5 << 3, &units);
    if (!owner || count > VTD_UNITS) return;
    unsigned mask = 0;
    for (unsigned i = 0; i < VTD_UNITS; i++) {
        if (i >= count) {
            if (bases[i]) return;
            continue;
        }
        unsigned bit = unit_bit(bases[i]);
        if (!bit || (mask & bit)) return;
        mask |= bit;
    }
    if (!(mask & unit_bit(owner))) return;
    nvme_remapper = owner;
    vtd_mask = mask;
}

static uint32_t get32(const uint8_t *at) {
    uint32_t n;
    __builtin_memcpy(&n, at, sizeof(n));
    return n;
}

static uint64_t get64(const uint8_t *at) {
    uint64_t n;
    __builtin_memcpy(&n, at, sizeof(n));
    return n;
}

static void say(const char *s) {
    while (*s) put_byte(*s++);
}

static void number(uint64_t n) {
    uint8_t digits[20];
    unsigned used = 0;
    do {
        digits[used++] = '0' + n % 10;
        n /= 10;
    } while (n);
    while (used) put_byte(digits[--used]);
}

// The UEFI map was fully validated before this call. Only borrow from
// an ACPI reclaim or NVS range, never from RAM, the tasks or device MMIO.
static int mapped(struct memory memory, uintptr_t addr, size_t size) {
    if (addr < 4096 || addr >= (1ULL << 47) || !size || size > (1ULL << 47) - addr) return 0;
    for (size_t pos = 0; pos < memory.size; pos += memory.stride) {
        const uint8_t *p = memory.map + pos;
        uint32_t type = get32(p);
        if (type != 9 && type != 10) continue;
        uint64_t base = get64(p+8), end = base + get64(p+24)*4096;
        if (base <= addr && addr+size <= end) return 1;
    }
    return 0;
}

static uint64_t records(struct memory memory, uintptr_t addr, uint32_t sig) {
    const uint8_t *p = (const uint8_t *)addr;
    if (!mapped(memory, addr, 36)) return 0;
    uint32_t length = sig ? get32(p+4) : 36;
    if (length < 36 || length > 1048576 || !mapped(memory, addr, length)) return 0;
    const struct allocation storage = {length, length, addr};
    const struct slice view = {&storage, 0, length};
    return vesper_boot_acpi(&view, sig);
}

// The MCFG table has been bounded and checked before lookup. Rely on
// the q35 memory map only for its fixed, supervisor-only PCIe aperture.
// Never search arbitrary bus ranges using a firmware-provided pointer.
static int discover(uintptr_t table) {
    size_t size = get32((const uint8_t *)table+4);
    const struct allocation allocation = {size, size, table};
    const struct slice data = {&allocation, 0, size};
    uintptr_t host = vesper_boot_ecam(&data, 0, 0);
    uintptr_t storage = vesper_boot_ecam(&data, 0, 5 << 3);
    if (host != 0xe0000000 || storage != host+0x28000) return 0;
    if (*(volatile const uint32_t *)host != 0x29c08086) return 0;
    volatile const uint32_t *slot = (volatile const uint32_t *)storage;
    if (slot[0] == 0x00101b36 && slot[2] >> 8 == 0x010802 && !(slot[3] & 0x007f0000))
        nvme_config = storage;
    say("PCIe  q35=1  NVMe=");
    number(nvme_config != 0);
    say("\n");
    return 1;
}

uint32_t trial_watchdog;

uint64_t firmware_handoff(const uint8_t *map, size_t length, size_t stride, uintptr_t root,
                          uint64_t ticket) {
    const struct allocation storage = {length, length, (uintptr_t)map};
    const struct slice input = {&storage, 0, length};
    VIEW(output, extents);
    uint64_t n = vesper_boot_uefi(&input, stride, &output);
    if (!n || n > sizeof(extents)) return 0;
    const struct slice valid = {output.owner, 0, n};
    if (!vesper_boot_covers(&valid, 12, 0x100000, 0x600000, 2)) return 0;
    say("UEFI  extents=");
    number(n/24);
    say("  reserved=6MiB\n");
    if (ticket) {
        if (ticket >> 17 || !(ticket & 0xffff) || (ticket & 0xffff) > 4096) return 0;
        trial_watchdog = ticket >> 16;
        say("Astral  generation=");
        number(ticket & 0xffff);
        say(trial_watchdog ? "  trial\n" : "  stable\n");
    }
    struct memory memory = {map, length, stride};
    uintptr_t xsdt = records(memory, root, 0);
    if (!xsdt) return 0;
    uint64_t tables = records(memory, xsdt, 0x54445358);
    if (!tables || tables > 512) return 0;
    uint64_t cpu = 0, ecam = 0, dmar = 0;
    uintptr_t mcfg = 0, routing = 0;
    for (size_t i = 0; i < tables; ++i) {
        uintptr_t addr = get64((const uint8_t *)xsdt + 36 + i*8);
        if (!mapped(memory, addr, 36)) return 0;
        uint32_t sig = get32((const uint8_t *)addr);
        uint64_t *value;
        if (sig == 0x43495041) value = &cpu;        // APIC
        else if (sig == 0x4746434d) { value = &ecam; mcfg = addr; }
        else if (sig == 0x52414d44) { value = &dmar; routing = addr; }
        else continue;
        if (*value) return 0;
        *value = records(memory, addr, sig);
        if (!*value) return 0;
    }
    if (!cpu || !ecam) return 0;
    say("ACPI  enabled=");
    number(cpu);
    say("  ECAM=");
    number(ecam);
    say("  DRHD=");
    number(dmar);
    say("\n");
    if (!discover(mcfg)) return 0;
    if (nvme_config && routing) {
        size_t bytes = get32((const uint8_t *)routing+4);
        const struct allocation desc = {bytes, bytes, routing};
        const struct slice data = {&desc, 0, bytes};
        // A rejected table leaves the storage profile without any
        // approved registers. The diskless console does not need VT-d.
        vtd_discover(&data, dmar);
    }
    return 1;
}
