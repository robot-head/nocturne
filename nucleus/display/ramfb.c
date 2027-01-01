// One boot-time QEMU fw_cfg transfer. The address of the descriptor,
// payload and destination is fixed by the image, never supplied by a task.
#include <stdint.h>
#include <stddef.h>
#include "../abi/slice.h"

extern uint64_t vesper_screen_selector(const struct slice *);
extern uint64_t vesper_screen_prepare(const struct slice *, uint64_t, uint64_t, uint64_t, uint64_t);
#define BE16 __builtin_bswap16
#define BE32 __builtin_bswap32
#define BE64 __builtin_bswap64

#if defined(__riscv)
#define FRAME 0x81000000UL
#define ISA 1
#define CFG 0x10100000UL
static inline void barrier(void) { __asm__ volatile("fence iorw, iorw" ::: "memory"); }
#elif defined(__aarch64__)
#define FRAME 0x41000000UL
#define ISA 2
#define CFG 0x09020000UL
static inline void barrier(void) { __asm__ volatile("dsb sy" ::: "memory"); }
#elif defined(__x86_64__)
#define FRAME 0x01000000UL
#define ISA 3
static inline void barrier(void) { __asm__ volatile("mfence" ::: "memory"); }
#else
#error unsupported board
#endif

static inline void select_item(uint16_t key) {
#if defined(__x86_64__)
    __asm__ volatile("outw %0, %w1" :: "a"(key), "d"(0x510) : "memory");
#else
    *(volatile uint16_t *)(CFG + 8) = BE16(key);
    barrier();
#endif
}

static inline uint8_t take(void) {
#if defined(__x86_64__)
    uint8_t v;
    __asm__ volatile("inb %w1, %0" : "=a"(v) : "d"(0x511) : "memory");
    return v;
#else
    return *(volatile uint8_t *)CFG;
#endif
}

static uint32_t item32(void) {
    uint32_t word = 0;
    for (int i = 0; i < 4; i++) word = (word << 8) | take();
    return word;
}

static uint16_t lookup(void) {
    select_item(0);
    if (item32() != 0x51454d55) return 0; // QEMU
    select_item(1);
    if (!(take() & 2)) return 0; // DMA
    select_item(0x19);
    uint32_t count = item32();
    if (count > 256) return 0;
    uint8_t row[64];
    VIEW(item, row);
    uint16_t selected = 0;
    for (uint32_t i = 0; i < count; ++i) {
        for (int j = 0; j < 64; ++j) row[j] = take();
        uint16_t key = vesper_screen_selector(&item);
        if (key) {
            if (selected) return 0;
            selected = key;
        }
    }
    return selected;
}

static uint8_t video[28] __attribute__((aligned(16)));
static struct {
    volatile uint32_t control;
    uint32_t size;
    uint64_t data;
} transfer __attribute__((aligned(16)));

extern uint64_t tables[];
int enable_output(void) {
    // Client and worker have distinct second-level directories. The
    // slot for VA 8 MiB must be vacant in both before publishing.
    VIEW(config, video);
    uint64_t leaf = vesper_screen_prepare(&config, ISA, FRAME, tables[2*512+4], tables[10*512+4]);
    if (!leaf) return 0;
    uint16_t key = lookup();
    if (!key) return 0;
    for (size_t i = 0; i < 0x200000/8; i++)
        ((volatile uint64_t *)FRAME)[i] = 0;
    transfer.data = BE64((uintptr_t)&video);
    transfer.size = BE32(sizeof(video));
    transfer.control = BE32(((uint32_t)key << 16) | 0x18);
    barrier();
#if defined(__x86_64__)
    __asm__ volatile("outl %0, %w1" :: "a"(0), "d"(0x514) : "memory");
    __asm__ volatile("outl %0, %w1" :: "a"(BE32((uintptr_t)&transfer)), "d"(0x518) : "memory");
#else
    *(volatile uint64_t *)(CFG + 16) = BE64((uintptr_t)&transfer);
#endif
    barrier();
    for (int i = 0; i < 100000; ++i) {
        uint32_t state = BE32(transfer.control);
        if (state & 1) return 0;
        if (state == 0) {
            barrier();
            tables[2*512+4] = leaf;
            return 1;
        }
    }
    return 0;
}
