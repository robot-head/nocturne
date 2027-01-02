/* Tier 2 client for the Nocturne compute port, little-endian Linux. */
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int transfer(int fd, int send, void *data, size_t len) {
    unsigned char *p = data;
    while (len) {
        ssize_t n = send ? write(fd, p, len) : read(fd, p, len);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return -1;
        len -= (size_t)n;
        p += n;
    }
    return 0;
}

static int submit(int fd, uint32_t id, uint32_t op, uint32_t n,
                  uint32_t *input, size_t bytes, uint32_t *out, size_t size) {
    uint32_t header[] = {0x3150474e, id, op, n};
    uint32_t ack[4];
    if (transfer(fd, 1, header, sizeof header) ||
        transfer(fd, 1, input, bytes) || transfer(fd, 0, ack, sizeof ack))
        return -1;
    if (ack[0] != 0x3152474e || ack[1] != id || !ack[2] || ack[3] != size)
        return -1;
    return transfer(fd, 0, out, size);
}

int main(void) {
    const char *gpu = getenv("NOCTURNE_GPU");
    const char *fd = getenv("NOCTURNE_GPU_FD");
    if (!gpu || !fd || strcmp(fd, "4")) return 2;
    uint32_t bins[] = {3, 4, 2, 8, 1};
    uint32_t matrices[] = {1, 2, 3, 4, 5, 6, 7, 8};
    uint32_t offsets[5], product[4];
    if (submit(4, 1, 1, 5, bins, sizeof bins, offsets, sizeof offsets) ||
        submit(4, 2, 2, 2, matrices, sizeof matrices, product, sizeof product))
        return 3;
    printf("%s offsets", gpu);
    for (unsigned i = 0; i < 5; i++) printf(" %u", offsets[i]);
    printf("\nproduct");
    for (unsigned i = 0; i < 4; i++) printf(" %u", product[i]);
    printf("\n");
    return 0;
}
