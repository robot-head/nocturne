// Compile with m1n1 headers for stage 1. Only the QEMU contract test
// supplies stand-ins for the machine state and vendor functions.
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

_Static_assert(MAX_CPUS <= NOCTURNE_M4_CPUS, "increase the release table");
enum { KEEP = 2, DEVICE = 3, CLAIMS = 448 };

static struct nocturne_handoff record __attribute__((aligned(16384)));
static uint64_t rows[CLAIMS * 3];
static size_t used;
extern uint64_t vesper_apple_layout(const uint64_t *, const uint64_t *, const uint64_t *);
extern uint64_t vesper_apple_register_map(const uint64_t *);

// The Vesper bounds-failure path has no console or return to firmware.
// ld.lld redirects these two imports only inside this relocatable object.
__attribute__((noreturn)) static void stop(void)
{
    for (;;)
        __asm__ volatile("wfe" ::: "memory");
}

__attribute__((noreturn)) void __wrap_exit(int status)
{
    (void)status;
    stop();
}

long __wrap_write(int fd, const void *buf, size_t n)
{
    (void)fd;
    (void)buf;
    (void)n;
    stop();
}

static bool claim(uint64_t base, uint64_t size, uint64_t kind)
{
    if (used == CLAIMS * 3 || !base || !size)
        return false;
    rows[used++] = base;
    rows[used++] = size;
    rows[used++] = kind;
    return true;
}

// ADT properties are only four-byte aligned. Check the exact length
// before copying even a scalar and never load through a u64 pointer.
static uint64_t little(const uint8_t *p, unsigned bytes)
{
    uint64_t x = 0;
    for (unsigned i = 0; i < bytes; i++)
        x |= (uint64_t)p[i] << (8 * i);
    return x;
}

static bool integer(int node, const char *key, unsigned bytes, uint64_t *out)
{
    uint32_t n = 0;
    const uint8_t *data = adt_getprop(adt, node, key, &n);
    if (!data || n != bytes)
        return false;
    *out = little(data, bytes);
    return true;
}

static bool same(const char *key, const char *word)
{
    for (unsigned i = 0; i < 32; i++) {
        if (key[i] != word[i])
            return false;
        if (!word[i])
            return true;
    }
    return false;
}

static bool reservations(const char *path)
{
    int node = adt_path_offset(adt, path);
    if (node < 0)
        return false;
    int count = adt_get_property_count(adt, node);
    if (count <= 0 || count > CLAIMS + 4)
        return false;
    int off = adt_first_property_offset(adt, node);
    size_t before = used;
    for (int i = 0; i < count; i++) {
        if (off <= 0)
            return false;
        uint32_t n = 0;
        const char *name = NULL;
        const uint8_t *value = adt_getprop_by_offset(adt, off, &name, &n);
        if (!name || !value)
            return false;
        if (!same(name, "name") && !same(name, "compatible") &&
            !same(name, "#address-cells") && !same(name, "#size-cells")) {
            if (!n || n % 16 || n / 16 > CLAIMS)
                return false;
            for (unsigned j = 0; j < n; j += 16) {
                uint64_t base = little(value + j, 8);
                uint64_t size = little(value + j + 8, 8);
                if ((base || size) && !claim(base, size, KEEP))
                    return false;
            }
        }
        if (i + 1 < count) {
            int next = adt_next_property_offset(adt, off);
            if (next <= off)
                return false;
            off = next;
        }
    }
    return used != before;
}

static int window(const char *path, struct nocturne_window *reg)
{
    int trace[9] = {0};
    int node = adt_path_offset_trace(adt, path, trace);
    if (node <= 0 || !trace[0] ||
        adt_get_reg(adt, trace, "reg", 0, &reg->base, &reg->size))
        return -1;
    return node;
}

// An absent optional property uses its architectural default. Never
// reinterpret a malformed property as an absent one.
static bool optional_word(int node, const char *key, uint64_t fallback, uint64_t *out)
{
    uint32_t n = 0;
    const uint8_t *p = adt_getprop(adt, node, key, &n);
    if (!p) {
        *out = fallback;
        return true;
    }
    if (n != 4)
        return false;
    *out = little(p, n);
    return *out != 0;
}

static bool interrupts(int node)
{
    struct nocturne_aic *irq = &record.irq;
    if (node < 0 || !integer(node, "aic-iack-offset", 4, &record.iack_offset))
        return false;
    if (adt_is_compatible(adt, node, "aic,3")) {
        irq->version = 3;
        if (!integer(node, "cap0-offset", 4, &irq->cap0) ||
            !integer(node, "maxnumirq-offset", 4, &irq->maxnumirq) ||
            !integer(node, "extint-baseaddress", 4, &irq->config))
            return false;
    } else if (adt_is_compatible(adt, node, "aic,2")) {
        irq->version = 2;
        irq->cap0 = 4;
        irq->maxnumirq = 12;
        if (!optional_word(node, "extint-baseaddress", 0x2000, &irq->config))
            return false;
    } else {
        return false;
    }
    if (!optional_word(node, "extintrcfg-stride", 0, &irq->config_stride) ||
        !optional_word(node, "intmaskset-stride", 0, &irq->mask_stride) ||
        !optional_word(node, "intmaskclear-stride", 0, &irq->unmask_stride))
        return false;
    const uint64_t len = offsetof(struct nocturne_handoff, extents);
    uint64_t header[] = {len, len, (uintptr_t)&record};
    return vesper_apple_register_map((uint64_t[]){(uintptr_t)header, 0, len}) == 1;
}

static bool devices(void)
{
    int aic = window("/arm-io/aic", &record.aic);
    if (!interrupts(aic))
        return false;
    const char *console = adt_path_offset(adt, "/arm-io/uart6/debug-console") > 0
                              ? "/arm-io/uart6" : "/arm-io/uart0";
    if (window(console, &record.uart) < 0 ||
        !claim(record.aic.base, record.aic.size, DEVICE) ||
        !claim(record.uart.base, record.uart.size, DEVICE))
        return false;
    if (record.aic.base <= record.uart.base)
        return record.uart.base - record.aic.base >= record.aic.size;
    return record.aic.base - record.uart.base >= record.uart.size;
}

static bool parked_cpus(void)
{
    if (boot_cpu_idx < 0 || boot_cpu_idx >= MAX_CPUS)
        return false;
    record.boot_mpidr = smp_get_mpidr(boot_cpu_idx);
    record.parked = 0;
    for (int i = 0; i < MAX_CPUS; i++) {
        if (i == boot_cpu_idx || !smp_is_alive(i))
            continue;
        uint64_t mpidr = smp_get_mpidr(i);
        uint64_t release = smp_get_release_addr(i);
        if (mpidr == record.boot_mpidr || (release & 7) || !claim(release, 8, KEEP) ||
            (release >= (uintptr_t)&record && release - (uintptr_t)&record < sizeof(record)))
            return false;
        for (unsigned j = 0; j < record.parked; j++)
            if (record.cpu[j].mpidr == mpidr || record.cpu[j].release == release)
                return false;
        record.cpu[record.parked++] = (struct nocturne_cpu){mpidr, release};
    }
    return true;
}

static uint64_t emit(uint64_t args[10])
{
    uint64_t header[] = {10, 10, (uintptr_t)args};
    uint64_t claims[] = {used, used, (uintptr_t)rows};
    uint64_t out[] = {NOCTURNE_M4_BYTES, NOCTURNE_M4_BYTES, (uintptr_t)record.extents};
    return vesper_apple_layout((uint64_t[]){(uintptr_t)header, 0, 10},
                               (uint64_t[]){(uintptr_t)claims, 0, used},
                               (uint64_t[]){(uintptr_t)out, 0, NOCTURNE_M4_BYTES});
}

int nocturne_m1n1_prepare(uint64_t image, uint64_t length, uint64_t entry)
{
    if (next_stage.entry || !adt || adt_check_header(adt) || (entry & 3) ||
        length < 4 || entry < image || entry - image > length - 4)
        return -1;
    int chosen = adt_path_offset(adt, "/chosen");
    uint64_t boot[10];
    if (chosen < 0 || !integer(chosen, "chip-id", 4, &boot[0]) || boot[0] != 0x8132 ||
        !integer(chosen, "dram-base", 8, &boot[1]) ||
        !integer(chosen, "dram-size", 8, &boot[2]))
        return -1;

    used = 0;
    if (!reservations("/chosen/memory-map") ||
        !reservations("/chosen/carveout-memory-map") ||
        !claim(boot_args_addr, sizeof(cur_boot_args), KEEP) ||
        !claim((uintptr_t)adt, cur_boot_args.devtree_size, KEEP) ||
        !claim((uintptr_t)&record, sizeof(record), KEEP) ||
        !claim((uintptr_t)rows, sizeof(rows), KEEP) || !devices())
        return -1;
    boot[3] = cur_boot_args.phys_base;
    boot[4] = cur_boot_args.mem_size;
    boot[6] = image;
    boot[7] = length;
    boot[8] = cur_boot_args.video.base;
    boot[9] = 0;
    if (boot[8]) {
        struct nocturne_window vram;
        if (window("/vram", &vram) < 0 || !claim(vram.base, vram.size, KEEP) ||
            !cur_boot_args.video.height || !cur_boot_args.video.stride ||
            __builtin_mul_overflow(cur_boot_args.video.stride, cur_boot_args.video.height,
                                   &boot[9]) ||
            boot[8] < vram.base || boot[9] > vram.size ||
            boot[8] - vram.base > vram.size - boot[9])
            return -1;
    }
    if (!parked_cpus())
        return -1;

    // heapblock_alloc(0) is m1n1's aligned high water mark. The raw
    // payload must already belong to this heap, never to a carveout.
    boot[5] = (uintptr_t)heapblock_alloc(0);
    if (image < cur_boot_args.top_of_kernel_data || image > boot[5] ||
        length > boot[5] - image)
        return -1;
    for (size_t j = 0; j < used; j += 3) {
        uint64_t base = rows[j], size = rows[j + 1];
        if (base <= image ? image - base < size : base - image < length)
            return -1;
    }
    uint64_t n = emit(boot);
    if (!n || n % 24 || n > NOCTURNE_M4_BYTES)
        return -1;
    record.image = image;
    record.image_size = length;
    record.extent_bytes = n;
    record.magic = NOCTURNE_M4_MAGIC;
    smp_set_wfe_mode(true);
    dc_cvac_range((void *)image, length);
    ic_ivau_range((void *)image, length);
    dc_cvac_range(&record, sizeof(record));
    next_stage.args[0] = (uintptr_t)&record;
    next_stage.args[1] = offsetof(struct nocturne_handoff, extents) + n;
    next_stage.args[2] = next_stage.args[3] = next_stage.args[4] = 0;
    next_stage.restore_logo = false;
    next_stage.entry = (generic_func *)entry;
    return 0;
}
