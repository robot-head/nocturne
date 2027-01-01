// Link the production boundary into a small, deterministic pipe fixture.
#define _GNU_SOURCE
#include <fcntl.h>
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <unistd.h>

extern int32_t confine_renderer(void);
extern int64_t read_pipe(uint8_t *, size_t);
extern int64_t write_pipe(const uint8_t *, size_t);

static void *child(void *arg) {
    if (*(uint8_t *)arg == 't') (void)syscall(SYS_getpid);
    return arg;
}

int main(void) {
    if (confine_renderer()) return 2;
    uint8_t op;
    if (read_pipe(&op, 1) != 1) return 3;
    switch (op) {
        case 'i': return read(1, &op, 1) < 0;
        case 'e': return write(2, &op, 1) < 0;
        case 'f': return open("/dev/null", O_RDONLY) < 0;
        case 's': {
            int local[2];
            return socketpair(AF_UNIX, SOCK_STREAM, 0, local) < 0;
        }
        case 'p':
        case 't': {
            pthread_t thread;
            void *reply = NULL;
            if (pthread_create(&thread, NULL, child, &op) ||
                pthread_join(thread, &reply) || reply != &op) return 4;
            return write_pipe(&op, 1) == 1 ? 0 : 5;
        }
        case 'm': {
            void *p = malloc((size_t)1 << 30);
            if (p) return 6;
            return write_pipe(&op, 1) == 1 ? 0 : 7;
        }
        case 'b': {
            uint8_t data[4096] = {0};
            for (;;) if (write_pipe(data, sizeof data) <= 0) return 8;
        }
        case 'z': return 0;
        default: return 9;
    }
}
