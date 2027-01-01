// No runtime libraries, device mappings, or kernel symbols. All memory
// references here use the calling capsule's virtual address space.
#include <stdint.h>
#include <stddef.h>

extern uint64_t invoke(uint64_t, uint64_t, uint64_t, uint64_t);

_Noreturn void exit(int code) {
    for (;;) (void)invoke(4, 3, (uint64_t)code, 0);
}

void *memcpy(void *out, const void *in, size_t n) {
    for (size_t i = 0; i < n; ++i) ((uint8_t *)out)[i] = ((const uint8_t *)in)[i];
    return out;
}
void *memset(void *out, int value, size_t n) {
    for (size_t i = 0; i < n; ++i) ((uint8_t *)out)[i] = (uint8_t)value;
    return out;
}
