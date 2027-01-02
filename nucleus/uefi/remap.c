// q35 VT-d register adapter, called with interrupts masked on the boot CPU.
// Translation stays enabled between transfers. Only the five private queue
// pages and the escrowed frame can receive leaf permissions from Vesper.
#include "../abi/slice.h"

extern uintptr_t nvme_remapper;
extern uint64_t queue_address(void);
extern uint64_t vesper_boot_domain(const struct slice *, uint64_t, uint64_t);
extern uint64_t vesper_boot_window(const struct slice *, uint64_t, uint64_t, uint64_t);
extern uint64_t vesper_boot_interrupts(const struct slice *, uint64_t);
extern void put_byte(uint64_t);
extern _Noreturn void stop_bad_mapping(void);

#define REG32(off) (*(volatile uint32_t *)(0x09004000UL+(off)))
#define REG64(off) (*(volatile uint64_t *)(0x09004000UL+(off)))
#define PCI_COMMAND (*(volatile uint16_t *)0x09001004UL)
#define MSIX_CONTROL (*(volatile uint16_t *)0x09001042UL)
#define MSIX(idx, word) (*(volatile uint32_t *)(0x09005000UL+(idx)*16+(word)*4))
#define PENDING (*(volatile uint32_t *)0x09007000UL)
#define LAPIC(off) (*(volatile uint32_t *)(0x09006000UL+(off)))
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
static _Alignas(4096) uint64_t ring[128][4];
static volatile uint32_t completion;
static uint32_t tail, sequence;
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

static void command(uint32_t value) {
    fence();
    REG32(0x18) = value;
    for (unsigned n = 0; n < 1000000; n++) {
        if ((REG32(0x1c) & (value | ACTIVE | CFI)) == value) return;
        __asm__ volatile("pause");
    }
    fail("command");
}

static void enqueue(uint64_t low, uint64_t high) {
    ring[tail][0] = low;
    ring[tail][1] = high;
    tail = (tail+1) % 128;
}

static void invalidate(void) {
    // The previous batch must be drained. QS=0 is 4 KiB, with 32-byte
    // descriptors in scalable mode. No other producer shares this queue.
    if (REG64(0x80) != tail*32 || REG64(0x88) != tail*32) fail("head");
    enqueue(0x11, 0); // Global context-cache invalidation
    enqueue(0xd2, 0); // Global IOTLB, drain both reads and writes
    enqueue(0x04, 0); // Global interrupt-entry cache
    ++sequence;
    completion = ~sequence;
    enqueue(((uint64_t)sequence << 32) | 0x65, (uintptr_t)&completion); // Fence + status write
    fence();
    REG64(0x88) = tail*32;
    for (unsigned n = 0; n < 1000000; n++) {
        if (REG32(0x34)) fail("fault");
        if (completion == sequence && REG64(0x80) == tail*32) {
            fence();
            return;
        }
        __asm__ volatile("pause");
    }
    fail("completion");
}

static void setup_vectors(void) {
    uint32_t low, high;
    __asm__ volatile("rdmsr" : "=a"(low), "=d"(high) : "c"(0x1b));
    // xAPIC, enabled on the single boot CPU. No logical destinations.
    if (high || (low & ~0x100u) != 0xfee00800 || LAPIC(0x20) != 0) fail("APIC");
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

void vtd_initialize(void) {
    if (nvme_remapper != 0xfed90000 || (PCI_COMMAND & 0x407) != 0x402) fail("routing");
    if ((REG64(0x08) & CAP_REQUIRED) != CAP_REQUIRED ||
        (REG64(0x10) & EXT_REQUIRED) != EXT_REQUIRED) fail("features");
    if (REG32(0x1c) & ACTIVE || REG32(0x34)) fail("handoff");
    VIEW(tree, translation);
    root = vesper_boot_domain(&tree, (uintptr_t)translation, queue_address());
    if (!root) fail("domain");
    REG64(0x20) = (uintptr_t)translation | 0x400; // RTADDR.TTM=01
    command(SRTP);
    // All IRTEs are initially absent. Publish only the entries needed
    // during the current DMA operation, while bus mastering is off.
    REG64(0xb8) = (uintptr_t)interrupts | 7; // 256 entries
    command(SIRTP);
    REG64(0x88) = 0;
    REG64(0x90) = (uintptr_t)ring | 0x800;
    command(QIE);
    invalidate();
    command(ACTIVE);
    setup_vectors();
    say("VT-d  scalable=1  QI=1  IR=1  NVMe=00:05.0\n");
    say("MSI-X  admin=224  io=225  APIC=0\n");
}

uint64_t vtd_window(uint64_t mode, uint64_t previous) {
    if (!root || (PCI_COMMAND & 0x407) != 0x402 ||
        (REG32(0x1c) & (ACTIVE | CFI)) != ACTIVE) fail("master");
    if (mode ? (vtd_armed || previous) : (!vtd_armed || previous != root)) fail("grant");
    MSIX_CONTROL = 0xc040;
    fence();
    if ((MSIX_CONTROL & 0xc000) != 0xc000 || (PENDING & 3)) fail("pending");
    VIEW(tree, translation);
    VIEW(routes, interrupts);
    if (!vesper_boot_window(&tree, root, queue_address(), mode)) fail("leaves");
    if (!vesper_boot_interrupts(&routes, mode)) fail("vectors");
    invalidate();
    MSIX(0, 3) = mode ? 0 : 1;
    MSIX(1, 3) = mode > 1 ? 0 : 1;
    fence();
    if (mode) MSIX_CONTROL = 0x8040;
    if ((MSIX_CONTROL & 0xc000) != (mode ? 0x8000 : 0xc000)) fail("mask");
    vtd_armed = mode != 0;
    return mode ? root : 1;
}
