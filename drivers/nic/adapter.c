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

#define MMIO_RISCV 0x10002000UL
#define MMIO_AARCH64 0x09001200UL
#define MMIO_X86_64 0x09005000UL
#define PCI_SELECTOR 0x80003000u
#define PCI_BAR 0xe0010000u
#define QUEUE_COUNT 2
#define STREAM_BIND vesper_nic_bind
#define STREAM_PCI vesper_nic_pci
#include "../transport/stream.h"

static uint8_t pages[2][4096] __attribute__((aligned(4096)));
static uint64_t mailbox[128], words, serial, ready;
static VIEW(rx, pages[0]);
static VIEW(tx, pages[1]);
static const struct allocation data = {1024, 1024, (uintptr_t)mailbox};
static const struct slice answer = {&data, 0, 1024};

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
        if (op == 2 && reg == 48 && !select_queue(value)) return 0;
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
