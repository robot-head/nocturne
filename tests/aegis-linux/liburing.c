#define _GNU_SOURCE
#include <liburing.h>
#include <string.h>
#include <unistd.h>

static int result(struct io_uring *ring, unsigned long long tag, int count) {
    struct io_uring_cqe *cqe = NULL;
    if (io_uring_wait_cqe(ring, &cqe)) return 1;
    if (cqe->user_data != tag || cqe->res != count || cqe->flags) return 2;
    io_uring_cqe_seen(ring, cqe);
    return 0;
}

int main(void) {
    struct io_uring ring;
    if (io_uring_queue_init(2, &ring, 0)) return 31;
    struct io_uring_probe *probe = io_uring_get_probe_ring(&ring);
    if (!probe || !io_uring_opcode_supported(probe, IORING_OP_READV)
        || !io_uring_opcode_supported(probe, IORING_OP_WRITE)
        || !io_uring_opcode_supported(probe, IORING_OP_NOP)) return 32;
    io_uring_free_probe(probe);

    int file = open("/example.txt", O_RDONLY);
    if (file < 0) return 33;
    for (unsigned i = 0; i < 5; ++i) {
        char data[4];
        struct iovec v[] = {{data, 1}, {data+1, 3}};
        struct io_uring_sqe *sqe = io_uring_get_sqe(&ring);
        if (!sqe) return 34;
        io_uring_prep_readv(sqe, file, v, 2, i);
        io_uring_sqe_set_data64(sqe, 0x1234567800000000ull+i);
        sqe = io_uring_get_sqe(&ring);
        if (!sqe) return 35;
        io_uring_prep_nop(sqe);
        io_uring_sqe_set_data64(sqe, i);
        if (io_uring_submit_and_wait(&ring, 2) != 2) return 36;
        if (result(&ring, 0x1234567800000000ull+i, 4) || result(&ring, i, 0)) return 37;
        if (memcmp(data, &"Nocturne"[i], sizeof(data))) return 38;
        sqe = io_uring_get_sqe(&ring);
        if (!sqe) return 39;
        io_uring_prep_write(sqe, STDOUT_FILENO, data, sizeof(data), 0);
        io_uring_sqe_set_data64(sqe, i);
        if (io_uring_submit(&ring) != 1 || result(&ring, i, 4)) return 40;
    }
    io_uring_queue_exit(&ring);
    return close(file) != 0;
}
