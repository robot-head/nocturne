// Supervisor-only ingress for the initial task. A device never supplies
// an address. Descriptors are immutable after the queue is enabled.
#include "../../nucleus/abi/slice.h"

extern uint64_t vesper_keyboard_bind(const struct slice *);
extern uint64_t vesper_keyboard_phase(uint64_t, uint64_t, uint64_t);
extern uint64_t vesper_keyboard_pci(uint64_t, uint64_t);
extern uint64_t vesper_keyboard_prepare(const struct slice *, uint64_t);
extern uint64_t vesper_keyboard_completion(uint64_t, uint64_t, uint64_t, uint64_t);
extern uint64_t vesper_keyboard_stroke(uint64_t, uint64_t);
extern uint64_t disk_capability(void);
extern int inspect_output(uint64_t, uint64_t);

#define MMIO_RISCV 0x10003000UL
#define MMIO_AARCH64 0x09001400UL
#define MMIO_X86_64 0x09009000UL
#define PCI_SELECTOR 0x80003800u
#define PCI_BAR 0xe0020000u
#define QUEUE_COUNT 1
#define STREAM_BIND vesper_keyboard_bind
#define STREAM_PCI vesper_keyboard_pci
#include "../transport/stream.h"

struct event_page {
    uint8_t desc[1024];
    uint16_t flags;
    volatile uint16_t available;
    uint16_t slots[64];
    uint8_t pad[124];
    uint16_t used_flags;
    volatile uint16_t producer;
    volatile struct { uint32_t id, bytes; } used[64];
    uint8_t gap[252];
    volatile uint64_t events[64];
    uint8_t tail[1536];
};
_Static_assert(offsetof(struct event_page, available) == 1026, "avail index");
_Static_assert(offsetof(struct event_page, producer) == 1282, "used index");
_Static_assert(offsetof(struct event_page, events) == 2048, "event start");
_Static_assert(sizeof(struct event_page) == 4096, "one device page");

static _Alignas(4096) struct event_page page;
static const struct allocation allocation = {4096, 4096, (uintptr_t)&page};
static const struct slice view = {&allocation, 0, 4096};
static uint16_t consumed;
static uint64_t modifiers;
static int active;
enum { INSPECT = 2048 };
static uint8_t pending[64];
static unsigned start, count, overrun;

static int start_input(void) {
    reset();
    if (!vesper_keyboard_prepare(&view, (uintptr_t)&page)) return 0;
    barrier();
#if defined(__x86_64__)
    command(0x406);
#endif
    uint64_t last = 0;
    for (unsigned step = 0; step <= 31; step++) {
        uint64_t action = vesper_keyboard_phase(step, (uintptr_t)&page, last);
        uint32_t op = action >> 60, reg = (action >> 32) & 0xffffu;
        uint32_t value = (uint32_t)action;
        if (op == 3) return 1;
        if (op != 1 && op != 2) return 0;
        last = access_device(reg, op == 2, value);
        if (op == 2 && reg == 48 && !select_queue(value)) return 0;
    }
    return 0;
}

static void poll_input(uint64_t snapshot) {
    // Consume at most one record per client trap. Acquire
    // the completion before reading the event. Publish it back only after
    // copying all eight bytes. A full FIFO cycles through the same slots.
    const uint16_t tail = page.producer;
    if (consumed == tail) return;
    barrier();
    const unsigned slot = consumed & 63;
    if (!vesper_keyboard_completion(consumed, tail, page.used[slot].id, page.used[slot].bytes)) {
        reset();
        halt();
    }
    const uint64_t event = page.events[slot];
    consumed++;
    barrier();
    page.available = (uint16_t)(consumed + 64);
    barrier();
    access_device(80, 1, 0);
    uint64_t answer = vesper_keyboard_stroke(modifiers, event);
    uint64_t change = modifiers ^ (answer >> 8);
    modifiers = answer >> 8;
    if (change & INSPECT) {
        uint64_t disk = disk_capability();
        if (disk && disk != 3 && disk != 4) halt();
        uint64_t access = disk ? disk - 2 : 0;
#ifdef NOCTURNE_NIC
        access |= 4;
#endif
        if (!inspect_output((modifiers & INSPECT) ? snapshot : 0, access)) halt();
        return;
    }
    uint8_t c = (uint8_t)answer;
    if (!c || (modifiers & INSPECT)) return;
    // Continue servicing attention events even if a client stops reading.
    // Cancel an overflowing line instead of executing a truncated command.
    if (count == sizeof pending) {
        start = 0;
        count = 1;
        pending[0] = 3;
        overrun = 1;
    }
    if (overrun) {
        if (c == 13 || c == 3 || c == 4) overrun = 0;
    } else {
        pending[(start + count++) & 63] = c;
    }
}

uint64_t keyboard(uint64_t action) {
    if (action == 0) return configure();
    if (action == 1 && !active) {
        if (!start_input()) {
            reset();
            return UINT64_MAX;
        }
        active = 1;
        return 1;
    }
    if ((action & 7) == 4 && active) {
        poll_input(action);
        return 0;
    }
    if (action == 2 && active && count && !(modifiers & INSPECT)) {
        uint8_t next = pending[start];
        pending[start] = 0;
        start = (start + 1) & 63;
        count--;
        return next;
    }
    if (action == 3 && active) {
        reset();
        active = 0;
        modifiers = 0;
        consumed = 0;
        start = count = overrun = 0;
        // The page is ours again only after the device reset.
        for (unsigned i = 0; i < 64; i++) {
            pending[i] = 0;
            page.events[i] = 0;
        }
        return 1;
    }
    return UINT64_MAX;
}
