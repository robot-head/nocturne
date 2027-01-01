// Bus operations for the private VirtIO link. The device sees only
// these two dedicated pages. A session has a single, non-reentrant caller.
#include "../../nucleus/abi/slice.h"
#include <stddef.h>

extern uint64_t vesper_nic_bind(const struct slice *);
extern uint64_t vesper_nic_phase(uint64_t, uint64_t, uint64_t);
extern uint64_t vesper_nic_pci(uint64_t, uint64_t);
extern uint64_t vesper_nic_prepare(const struct slice *, const struct slice *,
    const struct slice *, uint64_t, uint64_t, uint64_t);
extern uint64_t vesper_nic_collect(const struct slice *, const struct slice *,
    const struct slice *, uint64_t, uint64_t);
extern uint64_t timebase(void);

#if defined(__riscv)
#define WINDOW 0x10002000UL
extern _Noreturn void fatal(void);
#define halt fatal
static inline void barrier(void) { __asm__ volatile("fence iorw, iorw" ::: "memory"); }
#elif defined(__aarch64__)
#define WINDOW 0x09001200UL
extern _Noreturn void stop_bad_mapping(void);
#define halt stop_bad_mapping
static inline void barrier(void) { __asm__ volatile("dsb sy" ::: "memory"); }
#elif defined(__x86_64__)
#define WINDOW 0x09005000UL
extern _Noreturn void stop_bad_mapping(void);
#define halt stop_bad_mapping
static inline void barrier(void) { __asm__ volatile("mfence" ::: "memory"); }
#else
#error unsupported board
#endif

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

static uint8_t pages[2][4096] __attribute__((aligned(4096)));
static uint64_t mailbox[128], words, serial, ready;
static VIEW(rx, pages[0]);
static VIEW(tx, pages[1]);
static const struct allocation data = {1024, 1024, (uintptr_t)mailbox};
static const struct slice answer = {&data, 0, 1024};

#if defined(__x86_64__)
// Only 00:06.0 on the emulated PC. Validate BAR 4 with decoding and
// bus mastering disabled. The adjacent block function is at 00:05.0.
static void select_reg(uint32_t off) {
    __asm__ volatile("outl %0, %w1" :: "a"(0x80003000u | off), "d"(0xcf8) : "memory");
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
    uint64_t base = vesper_nic_bind(&view);
    if (base != 0xe0010000u) return 2;
    command(0x400);
    config_write(32, 0xffffffffu);
    if (config_read(32) != 0xffffc00cu) return 2;
    config_write(32, (uint32_t)base);
    config_write(36, 0);
    if (config_read(32) != (base | 12u) || config_read(36)) return 2;
    command(0x402);
    return base;
}
static uint16_t notifications[2];
#else
static uint64_t configure(void) { return 1; }
#endif

// The setup program and the common-config layout come from Vesper.
// An out-of-range access is never forwarded to a bus.
static uint32_t access_device(uint32_t reg, int write, uint32_t value) {
    uint32_t width = 4;
#if defined(__x86_64__)
    uint64_t decoded = vesper_nic_pci(reg, (uint64_t)write);
    width = decoded >> 32;
    reg = (uint32_t)decoded;
    if (width == 8 && !write) return reg;
    if (width == 16 && write && value < 2) {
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

static int transact(void) {
#if defined(__x86_64__)
    command(0x406);
#endif
    uint64_t last = 0;
    for (unsigned step = 0; step <= 44; step++) {
        uint64_t action = vesper_nic_phase(step, (uintptr_t)pages, last);
        uint32_t op = action >> 60, reg = (action >> 32) & 0xffffu;
        uint32_t value = (uint32_t)action;
        if (op == 3) {
            uint64_t start = timebase();
            while (*(volatile uint16_t *)&pages[0][514] != 1 ||
                   *(volatile uint16_t *)&pages[1][514] != 1) {
                if (timebase() - start > 200000000) return 0;
                barrier();
            }
            barrier();
            return 1;
        }
        if (op != 1 && op != 2) return 0;
        last = access_device(reg, op == 2, value);
#if defined(__x86_64__)
        if (op == 2 && reg == 48 && value < 2) {
            uint16_t offset = *(volatile uint16_t *)(WINDOW+30);
            barrier();
            if (offset >= 1024 || (value && offset == notifications[0])) return 0;
            notifications[value] = offset;
        }
#endif
    }
    return 0;
}

static uint64_t submit(uint64_t info) {
    uint64_t length = (info >> 16) & 65535;
    if (length > 256 || words != (length+7)/8) return 0;
    if ((info & 255) != 3 && ++serial > 0xffffffffu) return 0;
    struct slice request = {&data, 0, length};
    reset();
    if (!vesper_nic_prepare(&rx, &tx, &request, serial, info, (uintptr_t)pages)) return 0;
    int completed = transact();
    // No CPU access to packet contents until the device has released both pages.
    reset();
    if (!completed) return 0;
    return vesper_nic_collect(&rx, &tx, &answer, serial, info);
}

uint64_t network(uint64_t op, uint64_t value) {
    if (op == 0) return configure();
    if (op == 5 && value == 0) return 0x4e42;
    if (op == 6 && value == 0) {
        for (unsigned i = 0; i < 128; i++) mailbox[i] = 0;
        ready = 0;
        words = 0;
        return 1;
    }
    if (op == 7 && !ready && words < 32) {
        mailbox[words++] = value;
        return 1;
    }
    if (op == 8 && !ready) {
        uint64_t reply = submit(value);
        ready = 1;
        words = ((reply >> 16 & 65535) + 7) / 8;
        return reply;
    }
    if (op == 9 && ready && value < words && value < 128) return mailbox[value];
    return 0;
}
