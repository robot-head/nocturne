// Exercise the shipping handoff, queue producer, Vesper page tables and
// vector lifecycle with independent devices in place of privileged MMIO.
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../../nucleus/uefi/vtd.h"
#ifdef NDEBUG
#error The fixture requires active assertions
#endif

static uint16_t pci = 0x402, control = 64;
static uint32_t entries[65][4], pending, lapic[256];
#define PCI_COMMAND pci
#define MSIX_CONTROL control
#define MSIX(idx, word) entries[idx][word]
#define PENDING pending
#define LAPIC(off) lapic[(off)/4]

static uint32_t read32(unsigned, unsigned);
static uint64_t read64(unsigned, unsigned);
static void write32(unsigned, unsigned, uint32_t);
static void write64(unsigned, unsigned, uint64_t);
static uint64_t apic_base(void) { return 0xfee00900; }
static uintptr_t physical(const volatile void *);
#define NOCTURNE_VTD_FIXTURE
#include "../../nucleus/uefi/remap.c"

struct device {
    unsigned preflight, commands, batches;
    uint32_t status, faults;
    uint64_t head, tail, address, rt, irta;
};
static struct device model[VTD_UNITS];
static unsigned expected, storage, last, writes;
static const char *fault;

static int inject(const char *name) { return !strcmp(fault, name); }
void put_byte(uint64_t value) { putchar((int)value); }
_Noreturn void stop_bad_mapping(void) {
    if (inject("features") || inject("handoff") || inject("routing")) assert(!writes);
    exit(65);
}

uint64_t queue_address(void) { return 0x160000; }

static uintptr_t physical(const volatile void *ptr) {
    if (ptr == translation) return 0x120000;
    if (ptr == interrupts) return 0x128000;
    if (ptr == blocked) return 0x129000;
    if (ptr == masked) return 0x12a000;
    for (unsigned i = 0; i < VTD_UNITS; i++) {
        if (ptr == ring[i]) return 0x130000+i*4096;
        if (ptr == &queues[i].completion) return 0x134000+i*4;
    }
    abort();
}

static struct device *device(unsigned slot) {
    assert(slot < VTD_UNITS && (expected & (1u << slot)));
    return &model[slot];
}

static uint64_t read64(unsigned slot, unsigned reg) {
    struct device *u = device(slot);
    switch (reg) {
    case 0x08:
        u->preflight |= 1;
        return (3ULL << 54) | 0x200;
    case 0x10:
        u->preflight |= 2;
        return slot == last && inject("features") ? 0 : (1ULL << 46) | (1ULL << 43) | 10;
    case 0x20: return u->rt;
    case 0x80: return u->head;
    case 0x88: return u->tail;
    case 0x90:
        assert(u->batches);
        if (slot == last && inject("qemu8")) return u->address & ~0x800ULL;
        if (slot == last && inject("size")) return u->address | 1;
        return u->address;
    case 0xb8: return u->irta;
    default: abort();
    }
}

static uint32_t read32(unsigned slot, unsigned reg) {
    struct device *u = device(slot);
    if (reg == 0x1c) {
        u->preflight |= 4;
        return u->status;
    }
    assert(reg == 0x34);
    u->preflight |= 8;
    return u->faults;
}

static void before_write(void) {
    assert((pci & 0x407) == 0x402);
    for (unsigned i = 0; i < VTD_UNITS; i++)
        if (expected & (1u << i)) assert(model[i].preflight == 15);
    ++writes;
}

static void write32(unsigned slot, unsigned reg, uint32_t value) {
    before_write();
    struct device *u = device(slot);
    const uint32_t commands[] = {0x40000000, 0x01000000, 0x04000000, 0x86000000};
    assert(reg == 0x18 && u->commands < 4 && value == commands[u->commands]);
    if (u->commands == 0) assert(u->rt == (slot == storage ? 0x120400 : 0x129400));
    if (u->commands == 1) assert(u->irta == (slot == storage ? 0x128007 : 0x12a007));
    if (u->commands == 2) assert(u->address == 0x130800+slot*4096);
    if (u->commands == 3) {
        assert(u->batches == 1);
        if (slot == storage)
            for (unsigned i = 0; i < VTD_UNITS; i++)
                if (i != storage && (expected & (1u << i))) assert(model[i].commands == 4);
    }
    ++u->commands;
    if (slot != last || !inject("command")) u->status = value;
}

static void write64(unsigned slot, unsigned reg, uint64_t value) {
    before_write();
    struct device *u = device(slot);
    switch (reg) {
    case 0x20: u->rt = value; return;
    case 0xb8: u->irta = value; return;
    case 0x90: u->address = value; return;
    case 0x88: break;
    default: abort();
    }
    if (!u->address) {
        assert(!value && !u->tail);
        return;
    }
    // Independently walk the 256-bit QI descriptors. A head advance
    // alone cannot retire the grant without the matching status write.
    assert(u->head == u->tail && value == (u->head+128)%4096);
    unsigned first = u->head/32;
    ++u->batches;
    uint64_t low[] = {0x11, 0xd2, 0x04, ((uint64_t)u->batches << 32) | 0x65};
    for (unsigned k = 0; k < 4; k++) {
        const uint64_t *record = ring[slot][first+k];
        assert(record[0] == low[k] && !record[2] && !record[3]);
        assert(record[1] == (k == 3 ? 0x134000+4*slot : 0));
    }
    u->tail = u->head = value;
    if (slot != last || !inject("completion")) queues[slot].completion = u->batches;
    if (slot == last && inject("late-fault")) u->faults = 1;
}

static void tables(unsigned mode) {
    unsigned first = 6*512+(queue_address() >> 12);
    for (unsigned i = 0; i < 5; i++) {
        unsigned perm = (i == 0 || i == 2) ? 1 : 2;
        int active = mode && (mode > 1 || (i != 2 && i != 3));
        assert(translation[first+i] == (active ? queue_address()+4096*i+perm : 0));
    }
    assert(translation[7*512+128] == (mode == 2 ? 0x480002 : mode == 3 ? 0x480001 : 0));
    assert(interrupts[0] == (mode ? 0xe00001 : 0));
    assert(interrupts[1] == (mode ? 0x40028 : 0));
    assert(interrupts[2] == (mode > 1 ? 0xe10001 : 0));
    assert(interrupts[3] == (mode > 1 ? 0x40028 : 0));
    for (unsigned i = 0; i < 512; i++) assert(!blocked[i] && !masked[i]);
    assert(control == (mode ? 0x8040 : 0xc040));
    assert(vtd_armed == !!mode);
    for (unsigned i = 0; i < 65; i++) assert(entries[i][3] == !(mode && i < (mode == 1 ? 1u : 2u)));
}

int main(int argc, char **argv) {
    assert(argc == 5);
    expected = strtoul(argv[1], NULL, 0);
    storage = strtoul(argv[2], NULL, 0);
    fault = argv[3];
    uint8_t data[4096];
    size_t n = fread(data, 1, sizeof(data), stdin);
    assert(n && n < sizeof(data));
    const struct allocation raw = {n, n, (uintptr_t)data};
    const struct slice table = {&raw, 0, n};
    vtd_discover(&table, strtoul(argv[4], NULL, 0));
    if (inject("routing")) {
        assert(!vtd_mask && !nvme_remapper);
    } else {
        assert(expected == vtd_mask && nvme_remapper == VTD_BASE+storage*4096);
    }
    for (unsigned i = 0; i < VTD_UNITS; i++) if (expected & (1u << i)) last = i;
    if (inject("handoff")) model[last].status = TE;
    vtd_initialize();
    assert(enabled == expected && owner == storage);
    tables(0);
    if (inject("inactive")) model[last].status = 0;
    if (inject("root")) model[last].rt ^= 0x1000;
    if (inject("irta")) model[last].irta ^= 0x1000;
    if (inject("queue")) model[last].address ^= 0x1000;
    if (inject("width")) model[last].address ^= 0x800;
    if (inject("pending")) pending = 1;
    if (inject("head")) model[storage].head += 32;
    if (inject("master")) pci |= 4;
    if (inject("lost")) vtd_mask ^= 1u << last;
    for (unsigned i = 0; i < 96; i++) {
        unsigned mode = 1+i%3;
        uint64_t token = vtd_window(mode, 0);
        assert(token == 0x124000);
        tables(mode);
        if (inject("fault")) model[last].faults = 1;
        assert(vtd_window(0, token+inject("grant")) == 1);
        tables(0);
    }
    for (unsigned i = 0; i < VTD_UNITS; i++)
        assert(model[i].batches == (i == storage ? 193u : (expected >> i) & 1));
    return 0;
}
