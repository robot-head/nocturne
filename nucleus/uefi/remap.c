// q35 VT-d register adapter, called with interrupts masked on the boot CPU.
// Translation stays enabled between transfers. Only the five private queue
// pages and the escrowed frame can receive leaf permissions from Vesper.
#include "../abi/slice.h"
#include "vtd.h"
#ifndef NOCTURNE_VTD_FIXTURE
#include "vtd_io.h"
#endif

extern uint64_t queue_address(void);
extern uint64_t vesper_boot_domain(const struct slice *, uint64_t, uint64_t);
extern uint64_t vesper_boot_window(const struct slice *, uint64_t, uint64_t, uint64_t);
extern uint64_t vesper_boot_interrupts(const struct slice *, uint64_t);
extern void put_byte(uint64_t);
extern _Noreturn void stop_bad_mapping(void);

#define TE    (1u << 31)
#define SRTP  (1u << 30)
#define QIE   (1u << 26)
#define IRE   (1u << 25)
#define SIRTP (1u << 24)
#define CFI   (1u << 23)
#define ACTIVE (QIE | IRE | TE)
#define CAP_REQUIRED ((3ULL << 54) | (1ULL << 9))  // Drain reads/writes, 39 bits
#define EXT_REQUIRED ((1ULL << 46) | (1ULL << 43) | 10) // SLTS, SMTS, IR, QI

static _Alignas(4096) uint64_t translation[4096];
static _Alignas(4096) uint64_t interrupts[512];
// Unrelated remappers share immutable, empty tables. Each hardware
// unit has a private queue, producer index and completion word.
static _Alignas(4096) uint64_t blocked[512], masked[512];
static _Alignas(4096) uint64_t ring[VTD_UNITS][128][4];
static struct producer {
    volatile uint32_t completion;
    uint32_t tail, sequence;
    uint64_t readback;
} queues[VTD_UNITS];
static unsigned enabled;
static unsigned owner;
static uint64_t root_register(unsigned slot) {
    return physical(slot == owner ? translation : blocked) | 0x400; // RTADDR.TTM=01
}

static uint64_t vector_register(unsigned slot) {
    return physical(slot == owner ? interrupts : masked) | 7; // 256 entries
}

#define IQA_DW 0x800ULL
static uint64_t queue_register(unsigned slot) {
    return physical(ring[slot]) | IQA_DW; // 4 KiB, 256-bit descriptors
}

static uintptr_t root;
volatile uint32_t vtd_armed;

static void fence(void) {
    __asm__ volatile("mfence" ::: "memory");
}

static void say(const char *text) {
    while (*text) put_byte(*text++);
}

static _Noreturn void fail(const char *step) {
    say("VT-d  stopped at ");
    say(step);
    stop_bad_mapping();
}

static void command(unsigned slot, uint32_t value) {
    fence();
    write32(slot, 0x18, value);
    for (unsigned n = 0; n < 1000000; n++) {
        if ((read32(slot, 0x1c) & (value | ACTIVE | CFI)) == value) return;
        __asm__ volatile("pause");
    }
    fail("command");
}

static void enqueue(unsigned slot, uint64_t low, uint64_t high) {
    unsigned tail = queues[slot].tail;
    ring[slot][tail][0] = low;
    ring[slot][tail][1] = high;
    queues[slot].tail = (tail+1) % 128;
}

static void invalidate(unsigned slot) {
    struct producer *q = &queues[slot];
    // The previous batch must be drained. QS=0 is 4 KiB, with 32-byte
    // descriptors in scalable mode. No other producer shares this queue.
    if (read64(slot, 0x80) != q->tail*32 || read64(slot, 0x88) != q->tail*32) fail("head");
    enqueue(slot, 0x11, 0); // Global context-cache invalidation
    enqueue(slot, 0xd2, 0); // Global IOTLB, drain both reads and writes
    enqueue(slot, 0x04, 0); // Global interrupt-entry cache
    ++q->sequence;
    q->completion = ~q->sequence;
    enqueue(slot, ((uint64_t)q->sequence << 32) | 0x65, physical(&q->completion));
    fence();
    write64(slot, 0x88, q->tail*32);
    for (unsigned n = 0; n < 1000000; n++) {
        if (read32(slot, 0x34)) fail("fault");
        if (q->completion == q->sequence && read64(slot, 0x80) == q->tail*32) {
            fence();
            return;
        }
        __asm__ volatile("pause");
    }
    fail("completion");
}

static void setup_vectors(void) {
    // xAPIC, enabled on the single boot CPU. No logical destinations.
    if ((apic_base() & ~0x100ULL) != 0xfee00800 || LAPIC(0x20) != 0) fail("APIC");
    LAPIC(0x320) = 1u << 16; // Mask the firmware timer. Use the PIT.
    LAPIC(0x80) = 0;
    LAPIC(0xf0) = 0x1ff;
    if ((MSIX_CONTROL & 0x87ff) != 64 || (PENDING & 3)) fail("MSI-X");
    MSIX_CONTROL = 0xc040; // Function mask while replacing the table.
    for (unsigned i = 0; i < 65; i++) MSIX(i, 3) = 1;
    for (unsigned i = 0; i < 2; i++) {
        // Intel remappable format, no sub-handle. Message data must
        // stay zero. The IRTE supplies the vector, SID and destination.
        MSIX(i, 0) = 0xfee00010 | (i << 5);
        MSIX(i, 1) = 0;
        MSIX(i, 2) = 0;
    }
    fence();
    if ((MSIX_CONTROL & 0xc000) != 0xc000) fail("enable");
}

static void arm(unsigned slot) {
    write64(slot, 0x20, root_register(slot));
    command(slot, SRTP);
    write64(slot, 0xb8, vector_register(slot));
    command(slot, SIRTP);
    write64(slot, 0x88, 0);
    write64(slot, 0x90, queue_register(slot));
    command(slot, QIE);
    invalidate(slot);
    // QEMU 8.2 uses IQA.DW but omits it from readback. The 32-byte
    // stride has just been exercised through the final wait descriptor.
    // Pin the observed representation, including DW, for later checks.
    uint64_t observed = read64(slot, 0x90);
    if ((observed | IQA_DW) != queue_register(slot)) fail("queue");
    queues[slot].readback = observed;
    command(slot, ACTIVE);
    enabled |= 1u << slot;
}

static void check_units(void) {
    if (enabled != vtd_mask || !(enabled & (1u << owner))) fail("routing");
    for (unsigned i = 0; i < VTD_UNITS; i++) {
        if (!(enabled & (1u << i))) continue;
        if ((read32(i, 0x1c) & (ACTIVE | CFI)) != ACTIVE) fail("master");
        if (read32(i, 0x34)) fail("fault");
        if (read64(i, 0x20) != root_register(i)) fail("root");
        if (read64(i, 0xb8) != vector_register(i)) fail("irta");
        if (read64(i, 0x90) != queues[i].readback) fail("queue");
    }
}

void vtd_initialize(void) {
    unsigned target = unit_bit(nvme_remapper);
    if (enabled || (vtd_mask >> VTD_UNITS) || !(target & vtd_mask) ||
        (PCI_COMMAND & 0x407) != 0x402) fail("routing");
    // Complete preflight for every DRHD before the first register write.
    for (unsigned i = 0; i < VTD_UNITS; i++) {
        if (!(vtd_mask & (1u << i))) continue;
        if (target == (1u << i)) owner = i;
        if ((read64(i, 0x08) & CAP_REQUIRED) != CAP_REQUIRED ||
            (read64(i, 0x10) & EXT_REQUIRED) != EXT_REQUIRED) fail("features");
        if (read32(i, 0x1c) & ACTIVE || read32(i, 0x34)) fail("handoff");
    }
    VIEW(tree, translation);
    root = vesper_boot_domain(&tree, physical(translation), queue_address());
    if (!root) fail("domain");
    for (unsigned i = 0; i < VTD_UNITS; i++)
        if (i != owner && (vtd_mask & (1u << i))) arm(i);
    arm(owner);
    check_units();
    setup_vectors();
    say("VT-d  scalable=1  QI=1  IR=1  NVMe=00:05.0\n");
    say("MSI-X  admin=224  io=225  APIC=0\n");
}

uint64_t vtd_window(uint64_t mode, uint64_t previous) {
    if (!root || (PCI_COMMAND & 0x407) != 0x402) fail("master");
    check_units();
    if (mode ? (vtd_armed || previous) : (!vtd_armed || previous != root)) fail("grant");
    MSIX_CONTROL = 0xc040;
    fence();
    if ((MSIX_CONTROL & 0xc000) != 0xc000 || (PENDING & 3)) fail("pending");
    VIEW(tree, translation);
    VIEW(routes, interrupts);
    if (!vesper_boot_window(&tree, root, queue_address(), mode)) fail("leaves");
    if (!vesper_boot_interrupts(&routes, mode)) fail("vectors");
    // Only this unit's tables changed. Confirm the other units still
    // enforce their empty domains before issuing or retiring the loan.
    invalidate(owner);
    check_units();
    MSIX(0, 3) = mode ? 0 : 1;
    MSIX(1, 3) = mode > 1 ? 0 : 1;
    fence();
    if (mode) MSIX_CONTROL = 0x8040;
    if ((MSIX_CONTROL & 0xc000) != (mode ? 0x8000 : 0xc000)) fail("mask");
    vtd_armed = mode != 0;
    return mode ? root : 1;
}
