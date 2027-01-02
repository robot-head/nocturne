// Serial reflection fixture. No Linux-specific syscall numbers are needed.
#include <stdint.h>

#define CELL(x) (*(volatile uint64_t *)(uintptr_t)(x))
#define HELD (UINT64_C(1) << 63)
#define TOKEN UINT64_C(0xe5fa2ca21c9065f3)
extern uint64_t invoke(uint64_t, uint64_t, uint64_t, uint64_t);

#ifdef __aarch64__
static void set_tls(uint64_t value) {
    __asm__ volatile ("msr tpidr_el0, %0" :: "r"(value));
}
static uint64_t read_tls(void) {
    uint64_t value;
    __asm__ volatile ("mrs %0, tpidr_el0" : "=r"(value));
    return value;
}
#endif

#ifdef __x86_64__
#define NR 10
#define ARG 17
#elif defined(__aarch64__)
#define NR 8
#define ARG 0
#else
#define NR 17
#define ARG 10
#endif

#ifdef CLIENT
static _Noreturn void stop(unsigned result) {
    for (;;) invoke(4, 3, result, 0);
}

#define CHECK(expr) do { if (!(expr)) stop(__LINE__); } while (0)
_Noreturn void task(void) {
    CHECK(invoke(1, 0, 3, 0) == 13);
    CHECK(invoke(5, 7, 0, 0) == 13);
    CHECK(invoke(5, 9, 0x540003, 0) == 13);
    CHECK(invoke(5, 11, 1, 0) == 13);
    CELL(0x7ffff0) = TOKEN;
    CHECK(CELL(0x600000) != 0);
#ifdef __aarch64__
    set_tls(99);
#endif
    CHECK(invoke(5, 5, 0x5ffff0, 0) == (HELD | 1));
#ifdef __x86_64__
    CHECK(invoke(5, 8, 0x600000, 0) == 13);
    CHECK(invoke(5, 8, 0x520010, 0) == 0);
#elif defined(__aarch64__)
    CHECK(read_tls() == 99);
#endif
    CHECK(invoke(5, 7, NR, 0) == 4);
    CHECK(invoke(5, 7, ARG, 0) == TOKEN);
    CHECK(invoke(5, 7, 33, 0) == 13);
    CHECK(CELL(0x720010) == TOKEN && CELL(0x520010) != TOKEN);
    CELL(0x720010) = 42;
    CHECK(invoke(5, 9, 0x530003, 0) == 13 && invoke(5, 9, 0x580003, 0) == 13);
    CHECK(invoke(5, 9, 0x540002, 0) == 13 && invoke(5, 9, 0x540007, 0) == 13);
    CELL(0x740000) = TOKEN;
    CHECK(invoke(5, 9, 0x540001, 0) == 0);
    CHECK(invoke(5, 6, HELD - 13, 0) == (HELD | 2));
    CHECK(invoke(5, 7, ARG, 0) == 42);
    CHECK(invoke(5, 9, 0x540003, 0) == 0);
    // Copy to bank 3 with a new SP and TLS, switch both directions,
    // then retire the child. Bank 1 has never been initialized.
    CELL(0x720018) = 0x520018;
    const uint64_t child = (UINT64_C(3) << 48) | (UINT64_C(0x520019) << 24) | 0x5e0000;
    CHECK(invoke(5, 11, 1, 0) == 13);
    CHECK(invoke(5, 10, child + 4, 0) == 13);
    CHECK(invoke(5, 10, child, 0) == 0);
    CHECK(invoke(5, 7, 2, 0) == 0x5e0000);
    CHECK(invoke(5, 11, 0, 0) == 13);
    CHECK(invoke(5, 5, 0, 0) == (HELD | 3));
    CHECK(invoke(5, 7, ARG, 0) == 85);
    CHECK(invoke(5, 11, 0, 0) == 0);
    CHECK(invoke(5, 5, 21, 0) == (HELD | 4) && CELL(0x740000) == 73);
    CHECK(invoke(5, 7, ARG, 0) == 1);
    CHECK(invoke(5, 10, child, 0) == 13);
    CHECK(invoke(5, 11, 3, 0) == 0);
    CHECK(invoke(5, 5, 23, 0) == (HELD | 5));
    CHECK(invoke(5, 7, ARG, 0) == 86);
    CHECK(invoke(5, 12, 0, 0) == 0);
#ifdef __aarch64__
    CHECK(read_tls() == 99);
#endif
    CHECK(invoke(5, 9, 0x540000, 0) == 0);
    // The final call returns to a peer that touches the supervisor alias.
    CHECK(invoke(5, 5, 19, 0) == 32);
    CHECK(invoke(5, 7, ARG, 0) == 32);
    for (const char *p = "paired  reflection passed\n"; *p; ++p) invoke(4, 1, *p, 0);
    stop(0);
}
#else
static const volatile uint64_t expected = TOKEN;
static inline __attribute__((always_inline)) uint64_t request(uint64_t value) {
#ifdef __x86_64__
    uint64_t reply;
    __asm__ volatile ("syscall" : "=a"(reply) : "a"(4), "D"(value) : "rcx", "r11", "memory");
    return reply;
#elif defined(__aarch64__)
    register uint64_t nr __asm__("x8") = 4;
    register uint64_t arg __asm__("x0") = value;
    __asm__ volatile ("svc #0" : "+r"(arg) : "r"(nr) : "memory");
    return arg;
#else
    register uint64_t nr __asm__("a7") = 4;
    register uint64_t arg __asm__("a0") = value;
    __asm__ volatile ("ecall" : "+r"(arg) : "r"(nr) : "memory");
    return arg;
#endif
}

#ifdef __riscv
static void vector_write(uint64_t value) { (void)value; }
static int vector_read(uint64_t value) { (void)value; return 1; }
#else
extern void vector_write(uint64_t value);
extern int vector_read(uint64_t value);
#endif

static uint64_t tls_cookie(void) {
    uint64_t value;
#ifdef __x86_64__
    __asm__ volatile ("movq %%fs:0, %0" : "=r"(value) :: "memory");
#elif defined(__aarch64__)
    value = read_tls();
#else
    __asm__ volatile ("mv %0, tp" : "=r"(value));
#endif
    return value;
}

_Noreturn void task(void) {
    CELL(0x520010) = CELL(0x5ffff0);
    if (expected != CELL(0x520010)) (void)request(0);
#ifdef __aarch64__
    if (read_tls() != 0) (void)request(0);
    set_tls(42);
#elif defined(__riscv)
    __asm__ volatile ("li tp, 42");
#endif
    if (request(CELL(0x520010)) != (uint64_t)-13) (void)request(0);
    if (CELL(0x540000) != expected) (void)request(0);
    vector_write(1);
    uint64_t reply = request(tls_cookie());
    if (reply == 0) {
        if (!vector_read(1) || tls_cookie() != 0x520018) (void)request(0);
        vector_write(2);
        if (request(85) != 23 || !vector_read(2) || tls_cookie() != 0x520018) (void)request(0);
        (void)request(86);
    } else if (reply == 21 && tls_cookie() == 42 && vector_read(1)) {
        CELL(0x540000) = 73;
        if (request(1) != 19 || tls_cookie() != 42 || !vector_read(1)) (void)request(0);
#ifdef UNMAP
        (void)request(CELL(0x540000));
#else
        (void)request(CELL(0x720010));
#endif
    }
    for (;;) (void)request(0);
}
#endif
