// Unprivileged register and slice adapter. Only fixed grants become
// pointers. All syscall interpretation and bounds checks are in Vesper.
#include <stdint.h>
#include <stddef.h>

typedef uint64_t u64;
typedef uint8_t u8;
typedef struct { u64 length, capacity; void *bytes; } Region;
typedef struct { Region *source; u64 start, length; } View;
#define VIEW(key, ptr, count) \
    Region key##_region = {count, count, (void *)(ptr)}; \
    View key = {&key##_region, 0, count}

extern u64 invoke(u64, u64, u64, u64);
extern _Noreturn void exit(int);
extern void *memcpy(void *, const void *, size_t);
extern u64 vesper_sentry_dispatch(View *, View *, View *, View *, View *, View *, View *, View *);
extern const u64 launch[];
static u64 context[308], frame[32];
// Two 32 KiB serial streams and four private 8 KiB pipe queues.
static u8 streams[65536 + 4 * 8192];
#define HELD (UINT64_C(1) << 63)

long write(int fd, const void *text, size_t size) { return -1; }

static void send(const void *bytes, unsigned size) {
    const u8 *ptr = bytes;
    while (size--) if (invoke(4, 1, *ptr++, 0)) exit(41);
}

_Noreturn void task(void) {
    const u64 layout = launch[4], stack_length = launch[5], input_length = launch[6];
    const int dynamic = layout >> 62 == 1;
    const int custom = (layout & HELD) != 0 || dynamic;
    const int low = layout >> 62 == 3;
    const u64 first = low ? 0x10000 : 0;
    const u64 base = low ? 0 : 0x400000;
    const u64 writable = dynamic ? ((layout >> 26) & 255) * 4096
                       : custom ? ((layout >> 30) & 511) * 4096 : 0x120000;
    const u8 *initial = (const u8 *)(launch + (dynamic ? 13 : 11));
    if ((!custom && layout > 0x100000) || writable <= first || writable >= 0x140000
        || stack_length > 98304 || !stack_length
        || stack_length % 16 || input_length > 65536 || launch[10] > 1) exit(42);
    memcpy(context, launch, 4 * sizeof(u64));
    context[10] = context[11] = launch[7];
    context[12] = base + 0x140000;
    if (custom) {
        context[13] = base + first;
        context[31] = base + writable;
    }
    if (dynamic) {
        context[304] = 0x500000 + ((layout >> 56) & 63) * 4096;
        context[305] = launch[11];
        context[306] = launch[12];
    }
    context[15] = launch[8];
    context[16] = launch[9];
    context[30] = launch[10];
    memcpy((void *)(0x800000 - stack_length), initial, stack_length);
    VIEW(state, context, dynamic ? 308 : 304);
    VIEW(regs, frame, 32);
    // The automatic first view ends at the first writable page. For
    // dynamic images the second set of immutable pages lies inside the
    // data span. Both the page tables and the sentry check write access.
    // Guest addresses never become supervisor pointers.
    VIEW(code, 0x600000 + first, custom ? writable - first : layout);
    VIEW(constants, 0x700000, custom ? 0 : 0x20000);
    VIEW(input, initial + stack_length, input_length);
    VIEW(data, 0x600000 + writable, 0x180000 - writable);
    VIEW(stack, 0x7a0000, 0x60000);
    VIEW(output, streams, sizeof(streams));
    u64 reply = base + 0x200000 - stack_length;
    while (context[5] == 0) {
        if (context[4] >= context[3]) exit(43);
        if (context[30] && context[4] >= 4096) exit(50);
        u64 trap = invoke(5, 5 + (reply >> 63), reply & ~HELD, 0);
        if (trap != (HELD | (context[4] + 1))) exit(44);
        for (unsigned i = 0; i < 32; i++) frame[i] = invoke(5, 7, i, 0);
        reply = vesper_sentry_dispatch(&state, &regs, &code, &constants, &input, &data, &stack, &output);
        if (context[4] != (trap & ~HELD)) exit(45);
        if (context[14]) {
            if (invoke(5, 8, context[14] - 1, 0) != 0) exit(47);
            context[14] = 0;
        }
        if (context[21] > 64) exit(48);
        for (u64 i = 0; i < context[21]; ++i) {
            if (invoke(5, 9, context[20] + i * context[16], 0) != 0) exit(49);
        }
        context[21] = 0;
        // The handler chooses a bank in the same stopped address space.
        // The dispatcher independently checks the transition and prevents
        // more than one selection per trap.
        if (context[257]) {
            if (context[257] < 10 || context[257] > 12
                || invoke(5, context[257], context[258], 0) != 0) exit(51);
        }
        if (context[30]) {
            static const char tag[] = "\nNOC-CALL-1";
            static const char threaded[] = "\nNOC-THREAD-1";
            if (context[260] > 1) send(threaded, sizeof(threaded));
            else send(tag, sizeof(tag));
            send(context + 23, 7 * sizeof(u64));
            send(&reply, sizeof(reply));
            send(context + 22, sizeof(u64));
            if (context[260] > 1) {
                send(context + 261, 3 * sizeof(u64));
                send(context + 259, sizeof(u64));
            }
        }
        reply = context[259];
    }
    if (context[5] > 256 || context[6] > 32768 || context[7] > 32768) exit(46);
    static const char header[] = "\nNOC-SENTRY-1";
    uint32_t result[] = {context[5]-1, context[6], context[7], context[4]};
    send(header, sizeof(header));
    send(result, sizeof(result));
    send(streams, context[6]);
    send(streams + 32768, context[7]);
    exit(0);
}
