// Privileged access to one fixed modern VirtIO device. The including
// adapter selects its transport aperture and Vesper decoder at compile time.
#pragma once
#include "../../nucleus/abi/slice.h"
#include <stddef.h>

extern uint64_t timebase(void);

#if defined(__riscv)
#define WINDOW MMIO_RISCV
extern _Noreturn void fatal(void);
#define halt fatal
static inline void barrier(void) { __asm__ volatile("fence iorw, iorw" ::: "memory"); }
#elif defined(__aarch64__)
#define WINDOW MMIO_AARCH64
extern _Noreturn void stop_bad_mapping(void);
#define halt stop_bad_mapping
static inline void barrier(void) { __asm__ volatile("dsb sy" ::: "memory"); }
#elif defined(__x86_64__)
#define WINDOW MMIO_X86_64
extern _Noreturn void stop_bad_mapping(void);
#define halt stop_bad_mapping
static inline void barrier(void) { __asm__ volatile("mfence" ::: "memory"); }
#else
#error unsupported board
#endif

#if !defined(STREAM_NO_FAULT_HOOKS)
// Lowered slice checks can still emit the freestanding sequence fault
// path. Fail closed without handing an unchecked address to the UART.
long write(int fd, const void *address, size_t length) {
    (void)fd;
    (void)address;
    (void)length;
    halt();
}
_Noreturn void exit(int status) {
    (void)status;
    halt();
}
#endif

#if defined(__x86_64__)
// Validate BAR 4 with decoding and bus mastering disabled. The
// configuration selector and address are fixed by the trusted link.
static void select_reg(uint32_t off) {
    __asm__ volatile("outl %0, %w1" :: "a"(PCI_SELECTOR | off), "d"(0xcf8) : "memory");
}
static uint32_t config_read(uint32_t off) {
    uint32_t result;
    select_reg(off);
    __asm__ volatile("inl %w1, %0" : "=a"(result) : "d"(0xcfc) : "memory");
    return result;
}
static void config_write(uint32_t off, uint32_t v) {
    select_reg(off);
    __asm__ volatile("outl %0, %w1" :: "a"(v), "d"(0xcfc) : "memory");
}
static void command(uint16_t value) {
    select_reg(4);
    __asm__ volatile("outw %0, %w1" :: "a"(value), "d"(0xcfc) : "memory");
    if ((config_read(4) & 0x407) != value) halt();
}
static uint64_t configure(void) {
    uint64_t config[64];
    for (uint32_t i = 0; i < 64; i++) config[i] = config_read(i*4);
    VIEW(view, config);
    uint64_t base = STREAM_BIND(&view);
    if (base != PCI_BAR) return 2;
    command(0x400);
    config_write(32, 0xffffffffu);
    if (config_read(32) != 0xffffc00cu) return 2;
    config_write(32, (uint32_t)base);
    config_write(36, 0);
    if (config_read(32) != (base | 12u) || config_read(36)) return 2;
    command(0x402);
    return base;
}
static uint16_t notifications[QUEUE_COUNT];
#else
static uint64_t configure(void) { return 1; }
#endif

// The setup program and the common-config layout come from Vesper.
// An out-of-range access is never forwarded to a bus.
static uint32_t access_device(uint32_t reg, int write, uint32_t value) {
    uint32_t width = 4;
#if defined(__x86_64__)
    uint64_t decoded = STREAM_PCI(reg, (uint64_t)write);
    width = decoded >> 32;
    reg = (uint32_t)decoded;
    if (width == 8 && !write) return reg;
    if (width == 16 && write && value < QUEUE_COUNT) {
        reg = 0x3000u + 4u*notifications[value];
        width = 2;
    }
    if (reg >= 16384) halt();
#else
    if (reg >= 0x100) halt();
#endif
    uintptr_t address = WINDOW + reg;
    if (address & (width - 1)) halt();
    barrier();
    if (width == 1) {
        if (write) *(volatile uint8_t *)address = value;
        else value = *(volatile uint8_t *)address;
    } else if (width == 2) {
        if (write) *(volatile uint16_t *)address = value;
        else value = *(volatile uint16_t *)address;
    } else if (width == 4) {
        if (write) *(volatile uint32_t *)address = value;
        else value = *(volatile uint32_t *)address;
    } else halt();
    barrier();
    return value;
}

static void reset(void) {
    access_device(112, 1, 0);
    uint64_t start = timebase();
    while (access_device(112, 0, 0) != 0) {
        if (timebase() - start > 10000000) halt();
    }
#if defined(__x86_64__)
    command(0x402);
#endif
    barrier();
}

static int select_queue(uint32_t index) {
    if (index >= QUEUE_COUNT) return 0;
#if defined(__x86_64__)
    uint16_t offset = *(volatile uint16_t *)(WINDOW+30);
    barrier();
    if (offset >= 1024 || (index && offset == notifications[0])) return 0;
    notifications[index] = offset;
#endif
    return 1;
}
