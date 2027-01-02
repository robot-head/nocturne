// Relocatable m1n1 payload. Compile without GOT-based data references.
// The fixed link layout is shared with the 16 KiB Arm console.
#include "aic.h"
#include "fast.h"
#include "../abi/slice.h"

#define PAGE 0x4000UL
#define IMAGE_BYTES 0x4c0000UL
#define ARENA_BYTES 0x400000UL
#define WINDOW_OFFSET 0x180000UL

extern uint64_t vesper_apple_admit(const struct slice *, uint64_t, uint64_t, uint64_t,
                                   uint64_t, uint64_t);
extern uint64_t vesper_hal_prepare_m4(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t,
                                     uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);
extern uint8_t kernel_base[], text_end[], ro_end[], stack_guard[], stack_top[], image_end[];
extern uint64_t tables[][2048], init[];

uint64_t m4_tables_pa, m4_donation;
static uint64_t unwind;
static struct nocturne_handoff header;
static struct nocturne_fast local;
#ifndef NOCTURNE_M4_VIRT
static struct nocturne_controller controller;
static uint64_t slots[4096 * 3];
#endif

// Only a single transition page is identity mapped. The permanent
// kernel, user and Device VAs are below 0x42000000. Spare tables
// 3, 7 and 12 never participate in either permanent address space.
static void transition(uint64_t pa)
{
    unsigned top = pa >> 47;
    unsigned high = (pa >> 36) & 2047;
    unsigned mid = (pa >> 25) & 2047;
    unsigned l1 = top ? 3 : 1;
    unsigned l2 = (top || high) ? 7 : 2;
    if (top)
        tables[0][top] = (uintptr_t)tables[l1] | 3;
    if (top || high)
        tables[l1][high] = (uintptr_t)tables[l2] | 3;
    tables[l2][mid] = (uintptr_t)tables[12] | 3;
    tables[12][(pa >> 14) & 2047] = pa | 0x40000000000783ULL;
    unwind = top ? top : high ? 2048 + high : 4096 + mid;
}

static uint64_t arena(const struct nocturne_handoff *p, uint64_t count, uint64_t base)
{
    const uint64_t prefix = offsetof(struct nocturne_handoff, extents);
    if (!p || ((uintptr_t)p & (PAGE - 1)) || count < prefix + 24 || count > sizeof(*p) ||
        p->magic != NOCTURNE_M4_MAGIC || p->extent_bytes != count - prefix ||
        p->extent_bytes % 24)
        return 0;
    const struct allocation data = {count, count, (uintptr_t)p};
    const struct slice packet = {&data, 0, count};
    for (uint64_t i = 0; i < p->extent_bytes; i += 24) {
        uint64_t row[3];
        __builtin_memcpy(row, p->extents + i, sizeof(row));
        if (row[2] == (14UL << 32 | 1) && row[1] >= ARENA_BYTES) {
            uint64_t frame = vesper_apple_admit(&packet, (uintptr_t)p, base, IMAGE_BYTES,
                                               row[0], ARENA_BYTES);
            return frame << 12;
        }
    }
    return 0;
}

uint64_t m4_prepare(const struct nocturne_handoff *p, uint64_t count, uint64_t range)
{
    const uint64_t base = (uintptr_t)kernel_base;
    if (range > 6 || base < 0x42000000 || (uintptr_t)image_end - base != IMAGE_BYTES)
        return 0;
    uint64_t task = arena(p, count, base);
    if (!task)
        return 0;
    // IPS=5 also covers a 52-bit capable CPU running classic descriptors.
    uint64_t ips = range < 5 ? range : 5;
    uint64_t bits = ips < 3 ? 32 + ips * 4 : (ips == 3 ? 42 : (ips == 4 ? 44 : 48));
    uint64_t bound = 1UL << bits;
    if (base + IMAGE_BYTES > bound || task + ARENA_BYTES > bound ||
        p->aic.base + p->aic.size > bound || p->uart.base + p->uart.size > bound)
        return 0;
    m4_tables_pa = (uintptr_t)tables;
    if (vesper_hal_prepare_m4(m4_tables_pa, base, (uintptr_t)text_end,
                               (uintptr_t)ro_end, (uintptr_t)stack_guard,
                               (uintptr_t)stack_top, task, p->aic.base,
                               p->aic.size, p->uart.base))
        return 0;
    transition(base);
    // The original record will not be mapped after the transition.
    for (uint64_t i = 0; i < offsetof(struct nocturne_handoff, extents); i++)
        ((volatile uint8_t *)&header)[i] = ((const uint8_t *)p)[i];
    header.extent_bytes = 0;
    m4_donation = (task + WINDOW_OFFSET) >> 12;

    // Copy only the authenticated pair. Clear both stacks, the loan and
    // the final private pages. The source never becomes a user alias.
    volatile uint64_t *dst = (void *)task;
    for (uint64_t i = 0; i < 0x340000 / 8; i++)
        dst[i] = init[i];
    for (uint64_t i = 0x340000 / 8; i < ARENA_BYTES / 8; i++)
        dst[i] = 0;
    __asm__ volatile("dsb sy\n ic iallu\n dsb sy\n isb" ::: "memory");
    return (ips << 32) | 0x8090b510;
}

bool m4_online(void)
{
    // We are running on the permanent supervisor alias. Sever the entire
    // temporary subtree before an EL0 context or interrupt can run.
    tables[unwind / 2048][unwind % 2048] = 0;
    __asm__ volatile("dsb ishst\n tlbi vmalle1is\n dsb ish\n isb" ::: "memory");
    if (!nocturne_fast_online(&local, header.boot_mpidr))
        return false;
#ifndef NOCTURNE_M4_VIRT
    if (!nocturne_aic_init(&controller, &header, (void *)0x08000000, slots, 4096 * 3))
        return false;
#endif
    return true;
}
