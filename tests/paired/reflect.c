// Serial reflection fixture. No Linux-specific syscall numbers are needed.
#include <stdint.h>

#define CELL(x) (*(volatile uint64_t *)(uintptr_t)(x))
#define HELD (UINT64_C(1) << 63)
#define TOKEN UINT64_C(0xe5fa2ca21c9065f3)
extern uint64_t invoke(uint64_t, uint64_t, uint64_t, uint64_t);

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
    CELL(0x7ffff0) = TOKEN;
    CHECK(CELL(0x600000) != 0);
    CHECK(invoke(5, 5, 0x5ffff0, 0) == (HELD | 1));
    CHECK(invoke(5, 7, NR, 0) == 4);
    CHECK(invoke(5, 7, ARG, 0) == TOKEN);
    CHECK(invoke(5, 7, 33, 0) == 13);
    CHECK(CELL(0x720010) == TOKEN && CELL(0x520010) != TOKEN);
    CELL(0x720010) = 42;
    CHECK(invoke(5, 6, HELD - 13, 0) == (HELD | 2));
    CHECK(invoke(5, 7, ARG, 0) == 42);
    // The final call returns to a peer that touches the supervisor alias.
    CHECK(invoke(5, 5, 19, 0) == 32);
    CHECK(invoke(5, 7, ARG, 0) == 32);
    for (const char *p = "paired  reflection passed\n"; *p; ++p) invoke(4, 1, *p, 0);
    stop(0);
}
#else
static const volatile uint64_t expected = TOKEN;
static uint64_t request(uint64_t value) {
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

_Noreturn void task(void) {
    CELL(0x520010) = CELL(0x5ffff0);
    if (expected == CELL(0x520010) && request(CELL(0x520010)) == (uint64_t)-13
        && request(CELL(0x520010)) == 19) {
        (void)request(CELL(0x720010));
    }
    for (;;) (void)request(0);
}
#endif
