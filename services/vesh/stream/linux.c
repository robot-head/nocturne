/* Freestanding Linux launcher for the Vesper export ABI, version 2.
 * No libc, allocator, paths, argv, environment or interpreter. */
typedef unsigned long word;
_Static_assert(sizeof(word) == 8, "requires a 64-bit target");

struct buffer { word length, capacity; void *data; };
struct view { struct buffer *base; word start, length; };

extern word vesper_service_feed(const struct view *, word, struct view *, struct view *);

#if defined(__x86_64__)
enum { READ = 0, WRITE = 1, EXIT = 60 };
static long invoke(long op, long handle, void *data, word size) {
    __asm__ volatile ("syscall" : "+a"(op) : "D"(handle), "S"(data), "d"(size)
                      : "rcx", "r11", "memory", "cc");
    return op;
}
__asm__(".text\n.global _start\n_start:\n andq $-16, %rsp\n call serve\n ud2");
#elif defined(__aarch64__)
enum { READ = 63, WRITE = 64, EXIT = 93 };
static long invoke(long op, long handle, void *data, word size) {
    register long nr __asm__("x8") = op;
    register long a __asm__("x0") = handle;
    register void *b __asm__("x1") = data;
    register word c __asm__("x2") = size;
    __asm__ volatile ("svc 0" : "+r"(a) : "r"(b), "r"(c), "r"(nr) : "memory", "cc");
    return a;
}
__asm__(".text\n.global _start\n_start:\n bl serve\n brk #0");
#elif defined(__riscv) && __riscv_xlen == 64
enum { READ = 63, WRITE = 64, EXIT = 93 };
static long invoke(long op, long handle, void *data, word size) {
    register long nr __asm__("a7") = op;
    register long a __asm__("a0") = handle;
    register void *b __asm__("a1") = data;
    register word c __asm__("a2") = size;
    __asm__ volatile ("ecall" : "+r"(a) : "r"(b), "r"(c), "r"(nr) : "memory");
    return a;
}
__asm__(".text\n.global _start\n_start:\n call serve\n ebreak");
#else
#error unsupported architecture
#endif

/* A page plus an EOF event yields at most 4097 rows. Even six fields
 * with maximum-width u64 values and all their keys fit in 256 bytes. */
static unsigned char input[4096];
static unsigned char output[4097 * 256];
static word state[16];

static _Noreturn void finish(long code) {
    invoke(EXIT, code, (void *)0, 0);
    __builtin_unreachable();
}

_Noreturn void serve(void) {
    struct buffer slots = {16, 16, state};
    struct buffer page = {sizeof output, sizeof output, output};
    struct view cursor = {&slots, 0, 16};
    struct view response = {&page, 0, sizeof output};
    for (;;) {
        long count = invoke(READ, 0, input, sizeof input);
        if (count == -4) continue; /* EINTR */
        if (count < 0 || (word)count > sizeof input) finish(1);
        struct buffer bytes = {(word)count, sizeof input, input};
        struct view request = {&bytes, 0, (word)count};
        word length = vesper_service_feed(&request, count == 0, &cursor, &response);
        if (length > sizeof output) finish(2);
        word start = 0;
        while (start < length) {
            long done = invoke(WRITE, 1, output + start, length - start);
            if (done == -4) continue;
            if (done <= 0 || (word)done > length - start) finish(1);
            start += (word)done;
        }
        if (count == 0) finish(0);
    }
}

/* A violated compiler invariant must not leak unvalidated diagnostics
 * into the stream. Only serve() may submit bytes to the output handle. */
_Noreturn void exit(int code) {
    (void)code;
    finish(2);
}

long write(int fd, const void *data, word length) {
    (void)fd;
    (void)data;
    (void)length;
    finish(2);
}

/* This adapter has no auxiliary-vector grant. Select only the ISA
 * baseline on targets that discover extra lanes through AT_HWCAP. */
word getauxval(word index) {
    (void)index;
    return 0;
}
