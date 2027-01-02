// The two test ELFs have disjoint PT_LOAD ranges. This one supplies the
// m1n1 API and the stage-1 stack. The other is the regular EL1 init test
// with a packet check before the first store into the task arena.
#ifdef NOCTURNE_TEST_ADT
#include "fixture.h"
#else
#include "adt.h"
#include "heapblock.h"
#include "memory.h"
#include "smp.h"
#include "xnuboot.h"
#endif
#include "handoff.h"

#ifdef RAW_BASE
#define IMAGE RAW_BASE
#define LENGTH 0x4c0000UL
#define BOOT_ID 0
#else
#define IMAGE 0x40080000UL
#define LENGTH 0x180000UL
#define BOOT_ID 1
#endif
#define HEAP (IMAGE + LENGTH)
#define DRAM 0x40000000UL
#ifndef RAM_BYTES
#define RAM_BYTES 0x8000000UL
#endif
#define USABLE (RAM_BYTES - 0x1000000)
#ifdef DAMAGE_ARENA
#define FREE_START (DRAM + USABLE - 0x200000)
#else
#define FREE_START HEAP
#endif
#define SPIN 0x41000008UL
#define VRAM 0x42000000UL
#define AIC 0x08000000UL
#define UART 0x09000000UL

int boot_cpu_idx = 1;
uint64_t boot_args_addr = DRAM + 32768;
struct boot_args cur_boot_args = {
    .phys_base = DRAM, .mem_size = USABLE,
    .top_of_kernel_data = IMAGE, .devtree_size = 4096,
    .video = {.base = VRAM, .height = 128, .stride = 2048}
};
void *adt = (void *)(DRAM + 4096);
struct vector_args next_stage;
static unsigned wake, clean, sync_count;

enum rejected {
    SUCCESS, HEADER, CHIP, MISSING, WIDTH, NON_PROGRESS, BAD_LIST, BAD_RESERVATION,
    OVERLAP_KERNEL, DEVICE_RAM, SHARED_IO, UNKNOWN_AIC, IACK, DUPLICATE_MPIDR,
    DUPLICATE_SLOT, UNALIGNED_SLOT, BAD_SPIN, OVERFLOW, SHORT_HEAP, BAD_ENTRY,
    NO_CAP0, CAP_ALIAS, NO_LIMIT, BAD_CONFIG, NO_CONFIG, SHORT_STRIDE,
    BAD_STRIDE, ZERO_STRIDE, END
};
static enum rejected bad;

static bool equal(const char *a, const char *b)
{
    while (*a && *a == *b) {
        a++;
        b++;
    }
    return *a == *b;
}

void *heapblock_alloc(size_t n)
{
    return n ? NULL : (void *)(bad == SHORT_HEAP ? HEAP - 1 : FREE_START);
}

bool smp_is_alive(int cpu)
{
    return cpu == 0 || cpu == 1 || cpu == 3;
}

uint64_t smp_get_mpidr(int cpu)
{
    if (bad == DUPLICATE_MPIDR)
        return BOOT_ID;
    return cpu == 1 ? BOOT_ID : (cpu == 0 ? 1 - BOOT_ID : (unsigned)cpu);
}

uint64_t smp_get_release_addr(int cpu)
{
    if (bad == BAD_SPIN)
        return DRAM + RAM_BYTES;
    if (bad == UNALIGNED_SLOT)
        return SPIN + 1;
    return SPIN + (bad == DUPLICATE_SLOT ? 0 : 32 * cpu);
}

void smp_set_wfe_mode(bool mode)
{
    wake += mode;
}

void dc_cvac_range(void *p, size_t n)
{
    if ((p == (void *)IMAGE && n == LENGTH) || (p && n == sizeof(struct nocturne_handoff)))
        clean++;
}

void ic_ivau_range(void *p, size_t n)
{
    if (p == (void *)IMAGE && n == LENGTH)
        sync_count++;
}

int adt_check_header(const void *tree)
{
    return tree != adt || bad == HEADER;
}

int adt_path_offset(const void *tree, const char *path)
{
    const char *names[] = {"", "/chosen", "/chosen/memory-map",
                           "/chosen/carveout-memory-map", "/arm-io/aic",
                           "/arm-io/uart0", "/vram"};
    for (int i = 1; i < 7; i++)
        if (tree == adt && equal(path, names[i]) && !(bad == MISSING && i == 3))
            return i;
    return -1;
}

int adt_path_offset_trace(const void *tree, const char *path, int *trace)
{
    trace[0] = adt_path_offset(tree, path);
    return trace[0];
}

bool adt_is_compatible(const void *tree, int node, const char *name)
{
#ifdef AIC2
    return tree == adt && node == 4 && equal(name, "aic,2") && bad != UNKNOWN_AIC;
#else
    return tree == adt && node == 4 && equal(name, "aic,3") && bad != UNKNOWN_AIC;
#endif
}

int adt_get_reg(const void *tree, int *trace, const char *property, int index,
                uint64_t *base, uint64_t *span)
{
    if (tree != adt || trace[1] || !equal(property, "reg") || index)
        return -1;
    *span = 0x40000;
#ifdef RAW_BASE
    if (trace[0] == 4)
        *span = 0x100000;
#endif
    switch (trace[0]) {
        case 4: *base = bad == DEVICE_RAM ? IMAGE : AIC; break;
        case 5: *base = bad == SHARED_IO ? AIC : UART; break;
        case 6: *base = VRAM; break;
        default: return -1;
    }
    return 0;
}

const void *adt_getprop(const void *tree, int node, const char *name, uint32_t *size)
{
    static uint64_t value;
    if (tree != adt)
        return NULL;
    *size = 8;
    if (node == 4 && equal(name, "aic-iack-offset")) {
        value = bad == IACK ? 0x100000 : 0x38000;
        *size = 4;
#ifndef AIC2
    } else if (node == 4 && equal(name, "cap0-offset") && bad != NO_CAP0) {
        value = bad == CAP_ALIAS ? 0x38000 : 0x30;
        *size = 4;
    } else if (node == 4 && equal(name, "maxnumirq-offset") && bad != NO_LIMIT) {
        value = 0x38;
        *size = 4;
    } else if (node == 4 && equal(name, "extint-baseaddress") && bad != NO_CONFIG) {
        value = bad == BAD_CONFIG ? 0x10001 : 0x10000;
        *size = 4;
    } else if (node == 4 && equal(name, "extintrcfg-stride")) {
        value = 0x6000;
        *size = bad == SHORT_STRIDE ? 2 : 4;
    } else if (node == 4 && equal(name, "intmaskset-stride")) {
        value = bad == BAD_STRIDE ? 0x8041 : 0x6100;
        *size = 4;
    } else if (node == 4 && equal(name, "intmaskclear-stride")) {
        value = bad == ZERO_STRIDE ? 0 : 0x6200;
        *size = 4;
#endif
    } else if (node == 1 && equal(name, "dram-base")) {
        value = DRAM;
    } else if (node == 1 && equal(name, "dram-size")) {
        value = RAM_BYTES;
    } else if (node == 1 && equal(name, "chip-id")) {
        value = bad == CHIP ? 0x8131 : 0x8132;
        *size = bad == WIDTH ? 8 : 4;
    } else {
        return NULL;
    }
    return &value;
}

int adt_get_property_count(const void *tree, int node)
{
    return tree == adt && (node == 2 || node == 3) ? 2 : -1;
}

int adt_first_property_offset(const void *tree, int node)
{
    return tree == adt ? node * 10 : -1;
}

int adt_next_property_offset(const void *tree, int offset)
{
    return tree == adt ? offset + (bad != NON_PROGRESS) : -1;
}

const void *adt_getprop_by_offset(const void *tree, int offset, const char **name, uint32_t *size)
{
    static const uint64_t memory[] = {0x43000001, 64};
    static uint64_t firmware[] = {0x44000000, 12, 0x45003fff, 2};
    if (tree != adt)
        return NULL;
    if (offset % 10 == 0) {
        *name = "name";
        *size = 4;
        return "map";
    }
    if (offset == 21) {
        *name = "ANS";
        *size = sizeof(memory);
        return memory;
    }
    if (offset != 31)
        return NULL;
    firmware[0] = bad == OVERLAP_KERNEL ? IMAGE + 0x20 : 0x44000000;
    firmware[1] = bad == BAD_RESERVATION ? 0 : 0x40000;
    *name = "future-coprocessor";
    *size = sizeof(firmware) - (bad == BAD_LIST);
    return firmware;
}

static int find(const struct nocturne_handoff *p, uint64_t address)
{
    for (size_t i = 0; i < p->extent_bytes; i += 24) {
        uint64_t row[3];
        __builtin_memcpy(row, &p->extents[i], 24);
        if (address >= row[0] && address - row[0] < row[1] && row[2] >> 32 == 14)
            return (int)row[2];
    }
    return 0;
}

void exercise(void)
{
    for (bad = HEADER; bad < END; bad++) {
#ifdef AIC2
        if (bad >= NO_CAP0)
            break;
#endif
        cur_boot_args.video.height = bad == OVERFLOW ? UINT64_MAX : 128;
        if (!nocturne_m1n1_prepare(IMAGE, LENGTH, bad == BAD_ENTRY ? HEAP : IMAGE) ||
            next_stage.entry || clean || wake || sync_count)
            return;
    }
    bad = SUCCESS;
    if (nocturne_m1n1_prepare(IMAGE, LENGTH, IMAGE))
        return;
    const struct nocturne_handoff *p = (const void *)next_stage.args[0];
    if ((uintptr_t)next_stage.entry != IMAGE || !p || next_stage.args[2] ||
        next_stage.args[3] || next_stage.args[4] || next_stage.restore_logo ||
        p->magic != NOCTURNE_M4_MAGIC || p->boot_mpidr != BOOT_ID || p->parked != 2 ||
        p->cpu[0].release != SPIN || p->cpu[1].mpidr != 3 || p->iack_offset != 0x38000 ||
#ifdef AIC2
        p->irq.version != 2 || p->irq.cap0 != 4 || p->irq.maxnumirq != 12 ||
        p->irq.config != 0x2000 || p->irq.config_stride || p->irq.mask_stride ||
        p->irq.unmask_stride ||
#else
        p->irq.version != 3 || p->irq.cap0 != 0x30 || p->irq.maxnumirq != 0x38 ||
        p->irq.config != 0x10000 || p->irq.config_stride != 0x6000 ||
        p->irq.mask_stride != 0x6100 || p->irq.unmask_stride != 0x6200 ||
#endif
        clean != 2 || sync_count != 1 || wake != 1 || !p->extent_bytes ||
        p->extent_bytes > NOCTURNE_M4_BYTES || p->extent_bytes % 24 ||
        next_stage.args[1] != 656 + p->extent_bytes ||
        find(p, SPIN) != 2 || find(p, VRAM) != 2 || find(p, DRAM + USABLE) != 2 ||
        find(p, AIC) != 3 || find(p, UART) != 3 || find(p, IMAGE) != 2 ||
        find(p, (uintptr_t)p) != 2 || find(p, FREE_START) != 1 || find(p, 0x43000000) != 2 ||
        find(p, 0x44000000) != 2 || find(p, 0x45000000) != 2 || find(p, 0x45004000) != 2 ||
        !nocturne_m1n1_prepare(IMAGE, LENGTH, IMAGE))
        return;
#ifdef DAMAGE_PACKET
    ((struct nocturne_handoff *)p)->extent_bytes -= 24;
#endif
#ifdef DAMAGE_AIC
    ((struct nocturne_handoff *)p)->irq.maxnumirq = p->iack_offset;
#endif
    next_stage.entry((uintptr_t)p, next_stage.args[1], 0, 0, 0);
}
