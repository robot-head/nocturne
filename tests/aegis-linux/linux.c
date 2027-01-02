// Linux-only ABI. This program links to no Nocturne code or headers.
typedef unsigned long word;
#ifdef __x86_64__
enum { READ = 0, WRITE = 1, EXIT = 60, USER = 102, SOCKET = 41 };
enum { OPENAT = 257, SEEK = 8, CLOSE = 3, FSTAT = 5, PIPE2 = 293 };
enum { EPOLL_CREATE1 = 291, EPOLL_CTL = 233, EPOLL_PWAIT = 281 };
struct __attribute__((packed)) event { unsigned mask; word data; };
#else
enum { READ = 63, WRITE = 64, EXIT = 93, USER = 174, SOCKET = 198 };
enum { OPENAT = 56, SEEK = 62, CLOSE = 57, FSTAT = 80, PIPE2 = 59 };
enum { EPOLL_CREATE1 = 20, EPOLL_CTL = 21, EPOLL_PWAIT = 22 };
struct event { unsigned mask; word data; };
#endif

static word call6(word op, word a, word b, word c, word d, word e, word f) {
#ifdef __x86_64__
    word r;
    register word d3 __asm__("r10") = d;
    register word d4 __asm__("r8") = e;
    register word d5 __asm__("r9") = f;
    __asm__ volatile ("syscall" : "=a"(r) : "a"(op), "D"(a), "S"(b), "d"(c), "r"(d3), "r"(d4), "r"(d5)
                      : "cc", "rcx", "r11", "memory");
    return r;
#elif defined(__aarch64__)
    register word nr __asm__("x8") = op;
    register word r __asm__("x0") = a;
    register word x __asm__("x1") = b;
    register word y __asm__("x2") = c;
    register word d3 __asm__("x3") = d;
    register word d4 __asm__("x4") = e;
    register word d5 __asm__("x5") = f;
    __asm__ volatile ("svc #0" : "+r"(r) : "r"(nr), "r"(x), "r"(y), "r"(d3), "r"(d4), "r"(d5) : "memory");
    return r;
#else
    register word nr __asm__("a7") = op;
    register word r __asm__("a0") = a;
    register word x __asm__("a1") = b;
    register word y __asm__("a2") = c;
    register word d3 __asm__("a3") = d;
    register word d4 __asm__("a4") = e;
    register word d5 __asm__("a5") = f;
    __asm__ volatile ("ecall" : "+r"(r) : "r"(nr), "r"(x), "r"(y), "r"(d3), "r"(d4), "r"(d5) : "memory");
    return r;
#endif
}

static word call(word op, word a, word b, word c) {
    return call6(op, a, b, c, 0, 0, 0);
}

static _Noreturn void stop(word value) {
    for (;;) call(EXIT, value, 0, 0);
}

static void write_bytes(word fd, const char *buf, word size) {
    if (call(WRITE, fd, (word)buf, size) != size) stop(81);
}

static char buffer[32];

_Noreturn void probe(word *sp) {
    if ((word)sp % 16 || sp[0] != 2 || sp[3] != 0 || !sp[4]) stop(82);
    char *arg = (char *)sp[2];
    if (*arg == 'r') {
        word info[18];
        word fd = call(OPENAT, -100, (word)"etc/passwd", 0);
        if (fd != 3 || call(FSTAT, fd, (word)info, 0) || info[6] < 10) stop(88);
        if (call(OPENAT, -100, (word)"/etc/group", 0) != (word)-2) stop(89);
        if (call(OPENAT, -100, (word)"/etc/passwd", 1) != (word)-13) stop(90);
        if (call(SEEK, fd, 8, 0) != 8 || call(READ, fd, (word)buffer, 4) != 4) stop(91);
        write_bytes(1, buffer, 4);
        if (call(CLOSE, fd, 0, 0) || call(READ, fd, (word)buffer, 1) != (word)-9) stop(92);
        if (call(READ, 0, (word)buffer, 1)) stop(93);
        stop(0);
    }
    if (*arg == 'p') {
        // Run only inside the sentry. Check OCI identity and policy.
        if (call(USER, 0, 0, 0) != 1234 || call(SOCKET, 2, 1, 0) != (word)-13) stop(83);
        if (call(WRITE, 1, (word)-1, 8) != (word)-14) stop(84);
        if (call(0xf000, 0, 0, 0) != (word)-38) stop(85);
        stop(0);
    }
    if (*arg == 'f') {
        *(volatile char *)0x720000 = 1;
        stop(86);
    }
    int pair[2];
    if (call(PIPE2, (word)pair, 0x80800, 0)) stop(94);
    if (call(READ, pair[0], (word)buffer, 5) != (word)-11) stop(95);
    struct event request = {1, 0x123456789abcdef0}, events[2];
    word ep = call(EPOLL_CREATE1, 0x80000, 0, 0);
    if (ep > 1024 || call6(EPOLL_CTL, ep, 1, pair[0], (word)&request, 0, 0)) stop(99);
    if (call6(EPOLL_PWAIT, ep, (word)events, 2, 0, 0, 8)) stop(100);
    write_bytes(pair[1], arg, 5);
    if (call6(EPOLL_PWAIT, ep, (word)events, 2, 0, 0, 8) != 1
        || events[0].mask != 1 || events[0].data != request.data) stop(101);
    if (call(CLOSE, pair[1], 0, 0)) stop(96);
    if (call(READ, pair[0], (word)buffer, sizeof(buffer)) != 5) stop(97);
    if (call6(EPOLL_PWAIT, ep, (word)events, 2, 0, 0, 8) != 1
        || events[0].mask != 16 || events[0].data != request.data) stop(102);
    if (call(READ, pair[0], (word)buffer, 1) || call(CLOSE, pair[0], 0, 0)
        || call(CLOSE, ep, 0, 0)) stop(98);
    write_bytes(1, "hello ", 6);
    write_bytes(1, buffer, 5);
    for (;;) {
        word n = call(READ, 0, (word)buffer, sizeof(buffer));
        if (!n) break;
        if (n > sizeof(buffer)) stop(87);
        write_bytes(1, buffer, n);
    }
    write_bytes(2, "done\n", 5);
    stop(37);
}
