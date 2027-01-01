// No runtime libraries, device mappings, or kernel symbols. All memory
// references here use the calling capsule's virtual address space.
#include <stdint.h>
#include <stddef.h>

extern uint64_t invoke(uint64_t, uint64_t, uint64_t, uint64_t);
extern uint64_t vesper_bootsh_session(uint64_t);
#define FRAME ((volatile uint8_t *)(uintptr_t)0x420000)

_Noreturn void exit(int code) {
    for (;;) (void)invoke(4, 3, (uint64_t)code, 0);
}

uint64_t frame_byte(uint64_t off) {
    if (off >= 4096) exit(21);
    return FRAME[off];
}
void set_frame_byte(uint64_t off, uint64_t value) {
    if (off >= 4096 || value > 255) exit(22);
    FRAME[off] = (uint8_t)value;
}

void *memcpy(void *out, const void *in, size_t n) {
    for (size_t i = 0; i < n; ++i) ((uint8_t *)out)[i] = ((const uint8_t *)in)[i];
    return out;
}
void *memset(void *out, int value, size_t n) {
    for (size_t i = 0; i < n; ++i) ((uint8_t *)out)[i] = (uint8_t)value;
    return out;
}

// The Vesper bounds-failure path reports a static diagnostic before exit.
long write(int fd, const void *text, size_t size) {
    if ((fd != 1 && fd != 2) || size > 4096) return -1;
    for (size_t i = 0; i < size; ++i) {
        if (invoke(4, 1, ((const uint8_t *)text)[i], 0)) return -1;
    }
    return (long)size;
}

_Noreturn void task(void) {
#if defined(__riscv)
    const uint64_t isa = 1;
#elif defined(__aarch64__)
    const uint64_t isa = 2;
#elif defined(__x86_64__)
    const uint64_t isa = 3;
#else
#error "unsupported capsule ISA"
#endif
    exit((int)vesper_bootsh_session(isa));
}
