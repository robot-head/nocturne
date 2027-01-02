// Linux-only ABI. This program links to no Nocturne code or headers.
typedef unsigned long word;
#ifdef __x86_64__
enum { TID = 186, PID = 39, MASK = 14 };
enum { READ = 0, WRITE = 1, EXIT = 60, USER = 102, SOCKET = 41 };
enum { OPENAT = 257, SEEK = 8, CLOSE = 3, FSTAT = 5, PIPE2 = 293 };
enum { EPOLL_CREATE1 = 291, EPOLL_CTL = 233, EPOLL_PWAIT = 281 };
enum { FUTEX = 202, GETTIME = 228, SLEEP = 35, MAP = 9, PROTECT = 10, UNMAP = 11, PPOLL = 271 };
struct __attribute__((packed)) event { unsigned mask; word data; };
#else
enum { TID = 178, PID = 172, MASK = 135 };
enum { READ = 63, WRITE = 64, EXIT = 93, USER = 174, SOCKET = 198 };
enum { OPENAT = 56, SEEK = 62, CLOSE = 57, FSTAT = 80, PIPE2 = 59 };
enum { EPOLL_CREATE1 = 20, EPOLL_CTL = 21, EPOLL_PWAIT = 22 };
enum { FUTEX = 98, GETTIME = 113, SLEEP = 101, MAP = 222, PROTECT = 226, UNMAP = 215, PPOLL = 73 };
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

extern word start_thread(word, word, volatile unsigned *, volatile unsigned *);
extern word start_thread3(const word *, word);
static volatile unsigned parent_tid, child_tid, finished;

_Noreturn void child_entry(void) {
    word empty = 0, mask = 0;
    if (call6(MASK, 2, (word)&empty, (word)&mask, 8, 0, 0) || mask != 0x80) stop(118);
    word id = call(TID, 0, 0, 0);
    if (id != child_tid || id != parent_tid || id == call(PID, 0, 0, 0)) stop(120);
    write_bytes(1, "child\n", 6);
    finished = id;
    stop(0);
}

static _Noreturn void threads(void) {
    word mask = 0x40180; // SIGKILL and SIGSTOP must be ignored.
    if (call6(MASK, 2, (word)&mask, 0, 8, 0, 0)) stop(119);
    word stack = call6(MAP, 0, 32768, 3, 0x20022, -1, 0);
    if (stack >= (word)-4095) stop(121);
    for (unsigned i = 0; i < 3; ++i) {
        parent_tid = child_tid = finished = 0;
        // VM, FS, FILES, SIGHAND, THREAD, PARENT_SETTID, CHILD_SETTID,
        // CHILD_CLEARTID. Wait for the child to clear its own TID.
        word args[11] = {0x1310f00, 0, (word)&child_tid, (word)&parent_tid, 0, stack, 32768};
        word id = i == 0 ? start_thread(args[0], stack+32768, &parent_tid, &child_tid)
                         : start_thread3(args, i == 1 ? 64 : sizeof(args));
        if (id != i+2 || id != parent_tid) stop(122);
        while (child_tid) {
            word result = call6(FUTEX, (word)&child_tid, 0, id, 0, 0, 0);
            if (result && result != (word)-11) stop(123);
        }
        if (finished != id || call(TID, 0, 0, 0) != call(PID, 0, 0, 0)) stop(124);
    }
    if (call(UNMAP, stack, 32768, 0)) stop(125);
    stop(0);
}

// Use the offsets returned by io_uring_setup, including SINGLE_MMAP.
// The program talks directly to the public Linux ABI on all three ISAs.
struct offsets {
    unsigned head, tail, mask, count, flags, dropped, array, reserved;
    word user;
};
static struct {
    unsigned entries, completions, flags, cpu, idle, features, work, reserved[3];
    struct offsets sq, cq;
} params;
struct sqe {
    unsigned op, fd;
    word offset, address;
    unsigned size, flags;
    word user, extra[3];
};
struct cqe { word user; int result; unsigned flags; };
_Static_assert(sizeof(params) == 120 && sizeof(struct sqe) == 64 && sizeof(struct cqe) == 16, "ABI");

static _Noreturn void ring(void) {
    word fd = call(425, 2, (word)&params, 0);
    if (fd > 1024 || !(params.features & 1) || params.entries != 2) stop(111);
    // cq_off.cqes occupies the same offset as sq_off.dropped.
    word length = params.cq.dropped + params.completions * sizeof(struct cqe);
    word sq_length = params.entries * sizeof(struct sqe);
    word page = call6(MAP, 0, length, 3, 0x8001, fd, 0);
    word sqes = call6(MAP, 0, sq_length, 3, 1, fd, 0x10000000);
    if (page >= (word)-4095 || sqes >= (word)-4095) stop(112);
    volatile unsigned *indices = (void *)(page + params.sq.array);
    volatile unsigned *tail = (void *)(page + params.sq.tail);
    volatile unsigned *done = (void *)(page + params.cq.tail);
    volatile unsigned *seen = (void *)(page + params.cq.head);
    volatile struct sqe *sq = (void *)sqes;
    volatile struct cqe *cq = (void *)(page + params.cq.dropped);
    for (unsigned i = 0; i < 6; ++i) {
        unsigned index = (i+1) & 1;
        sq[index].op = (i & 1) ? 23 : 22;
        sq[index].fd = i & 1;
        sq[index].address = (word)buffer;
        sq[index].size = 3;
        sq[index].user = 0xface123400000000ul+i;
        indices[i & 1] = index;
        __atomic_store_n(tail, i+1, __ATOMIC_RELEASE);
        if (call6(426, fd, 1, 1, 1, 0, 8) != 1) stop(113);
        if (__atomic_load_n(done, __ATOMIC_ACQUIRE) != i+1) stop(114);
        unsigned k = i & (params.completions-1);
        if (cq[k].user != 0xface123400000000ul+i || cq[k].result != 3 || cq[k].flags) stop(115);
        __atomic_store_n(seen, i+1, __ATOMIC_RELEASE);
    }
    if (call(UNMAP, sqes, sq_length, 0) || call(UNMAP, page, length, 0) || call(CLOSE, fd, 0, 0)) stop(116);
    stop(0);
}

static void timers(void) {
    word a[2], b[2], delay[] = {0, 1000000};
    word page = call6(MAP, 0, 4096, 3, 34, -1, 0);
    if (page >= (word)-4095 || *(volatile unsigned *)page) stop(103);
    *(volatile unsigned *)page = 42;
    if (call(PROTECT, page, 4096, 1)) stop(104);
    if (call(FUTEX, page, 128, 1) != (word)-11) stop(105);
    if (call(FUTEX, page, 129, 1)) stop(106);
    if (call(GETTIME, 1, (word)a, 0) || call(SLEEP, (word)delay, 0, 0)
        || call(GETTIME, 1, (word)b, 0)) stop(107);
    if (b[0] < a[0] || (b[0]-a[0])*1000000000 + b[1]-a[1] < delay[1]) stop(108);
    if (call6(FUTEX, page, 128, 42, (word)delay, 0, 0) != (word)-110) stop(109);
    if (call(UNMAP, page, 4096, 0)) stop(110);
}

_Noreturn void probe(word *sp) {
    if ((word)sp % 16 || sp[0] != 2 || sp[3] != 0 || !sp[4]) stop(82);
    char *arg = (char *)sp[2];
#ifdef SEALED
    static volatile word seal __attribute__((section(".data.rel.ro"))) = 42;
    if (seal != 42) stop(126);
    if (*arg == 's') {
        seal = 7;
        stop(127);
    }
#endif
    if (*arg == 't') threads();
    if (*arg == 'u') ring();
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
    timers();
    int pair[2];
    if (call(PIPE2, (word)pair, 0x80800, 0)) stop(94);
    if (call(READ, pair[0], (word)buffer, 5) != (word)-11) stop(95);
    struct event request = {1, 0x123456789abcdef0}, events[2];
    word ep = call(EPOLL_CREATE1, 0x80000, 0, 0);
    if (ep > 1024 || call6(EPOLL_CTL, ep, 1, pair[0], (word)&request, 0, 0)) stop(99);
    if (call6(EPOLL_PWAIT, ep, (word)events, 2, 0, 0, 8)) stop(100);
    write_bytes(pair[1], arg, 5);
    struct { int fd; short request, seen; } pollset[2] = {{pair[0], 1, 0}, {ep, 1, 0}};
    word zero[] = {0, 0};
    if (call6(PPOLL, (word)pollset, 2, (word)zero, 0, 8, 0) != 2
        || pollset[0].seen != 1 || pollset[1].seen != 1) stop(111);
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
