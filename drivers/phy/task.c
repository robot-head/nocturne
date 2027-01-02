// The image links the Vesper envelope and its C provider as a self-contained
// unprivileged process. No libc or board symbol crosses the link boundary.
#include <stdint.h>
#include <stddef.h>

extern uint64_t vesper_phy_poll(uint32_t);
extern uint64_t invoke(uint64_t, uint64_t, uint64_t, uint64_t);

_Noreturn void exit(int code) {
    for (;;) (void)invoke(4, 3, code, 0);
}

// One registry entry and one view header can coexist. There is no
// general heap. Refuse duplicate frees and oversized or excess requests.
static _Alignas(16) unsigned char record[2][128];
static unsigned busy;
void *malloc(size_t bytes) {
    if (bytes > sizeof record[0]) return NULL;
    for (unsigned i = 0; i < 2; i++) {
        if (!(busy & (1u << i))) {
            busy |= 1u << i;
            return record[i];
        }
    }
    return NULL;
}
void free(void *p) {
    if (!p) return;
    for (unsigned i = 0; i < 2; i++) {
        if ((busy & (1u << i)) && p == record[i]) {
            busy &= ~(1u << i);
            return;
        }
    }
    exit(22);
}
void *memcpy(void *dst, const void *src, size_t n) {
    for (size_t i = 0; i < n; i++)
        ((unsigned char *)dst)[i] = ((const unsigned char *)src)[i];
    return dst;
}
long write(int fd, const void *data, size_t len) {
    if (fd != 1 && fd != 2) return -1;
    for (size_t i = 0; i < len; i++) {
        if (invoke(4, 1, ((const unsigned char *)data)[i], 0)) return -1;
    }
    return (long)len;
}

_Noreturn void task(void) {
    const uint64_t grant = invoke(1, 0, 3, 0);
    if (grant != 129 || invoke(2, grant, 0x580000, 3)) exit(23);
    if (vesper_phy_poll(0) != 1000) exit(24);
    for (unsigned port = 1; port <= 7; port++)
        if (vesper_phy_poll(port) != 0) exit(25);
    // A failed poll, failed mapping and rejected report all retire their
    // resources. Reopening exercises both cleanup paths and handle reuse.
    if (vesper_phy_poll(0) != 1000 || busy) exit(26);
    if (invoke(2, grant, 0x580000, 0)) exit(27);
    const char msg[] = "PHY  1000 Mbps, rejected 7 invalid reports and calls\n";
    if (write(1, msg, sizeof msg - 1) != sizeof msg - 1) exit(28);
    exit(0);
}
