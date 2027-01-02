// The client owns the only framebuffer grant. No privileged pointers,
// firmware, device registers, retained references or host UI calls.
#include "../../nucleus/abi/slice.h"
#include <stddef.h>

extern uint64_t invoke_raw(uint64_t, uint64_t, uint64_t, uint64_t);
extern uint64_t vesper_monitor_start(const struct slice *, const struct slice *, uint64_t, uint64_t);
extern uint64_t vesper_monitor_feed(const struct slice *, const struct slice *, uint64_t, uint64_t);
extern uint64_t vesper_monitor_present(const struct slice *, const struct slice *, uint64_t,
                                       const struct slice *);
extern const uint8_t glass_atlas[14320], glass_banner[];
#define SURFACE (*(uint64_t (*)[262144])(uintptr_t)0x800000)
// The two fixed views are read-only and valid throughout this task.
static const struct allocation screen = {262144, 262144, (uintptr_t)SURFACE};
static const struct allocation data = {sizeof glass_atlas, sizeof glass_atlas, (uintptr_t)glass_atlas};
static const struct slice frame = {&screen, 0, 262144};
static const struct slice art = {&data, 0, sizeof glass_atlas};
static uint64_t architecture, cursor, volume;

void screen_init(uint64_t isa) {
    architecture = isa;
}

static void put(uint64_t byte) {
    cursor = vesper_monitor_feed(&frame, &art, cursor, byte);
}

// Borrow the caller's bounded stack packet. No operation on the serial
// stream can select this endpoint. The renderer checks the entire view.
uint64_t present(const uint8_t *packet, size_t size) {
    if (!cursor || !packet || size < 24 || size > 4120) return 0;
    const struct allocation owner = {size, size, (uintptr_t)packet};
    const struct slice view = {&owner, 0, size};
    uint64_t next = vesper_monitor_present(&frame, &art, cursor, &view);
    if (!next) return 0;
    cursor = next;
    return packet[4];
}

static void open_screen(uint64_t network) {
    uint64_t grants = volume | (network == 0x4e42 ? 4 : 0);
    cursor = vesper_monitor_start(&frame, &art, architecture, grants);
    // The kernel already emitted this banner on the serial line.
    for (size_t i = 0; glass_banner[i]; ++i) put(glass_banner[i]);
}

uint64_t invoke(uint64_t op, uint64_t a, uint64_t b, uint64_t c) {
    if (op == 4 && a == 1 && cursor) put(b);
    if (op == 4 && a == 3) {
        for (size_t i = 0; i < 262144; ++i) ((volatile uint64_t *)SURFACE)[i] = 0;
    }
    uint64_t reply = invoke_raw(op, a, b, c);
    // The shell queries its volume followed by its broker before login.
    // Only these two kernel replies establish the status outside the scroll area.
    if (op == 3 && !c && !cursor) {
        if (b == 4 && (reply >> 16) == 0x4f58) volume = (reply & 0x8000) ? 2 : 1;
        if (b == 5) open_screen(reply);
    }
    return reply;
}
