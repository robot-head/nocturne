// QEMU-only fixture. The same entry point and VA layout are used by
// both programs. None of these probes are linked into the serial shell.
#include <stdint.h>

#define DELIVERED (UINT64_C(1) << 63)
#define WINDOW ((volatile uint64_t *)(uintptr_t)0x580000)
#define PRIVATE ((volatile uint64_t *)(uintptr_t)0x520000)
#define COOKIE UINT64_C(0x73546172646f776e)
extern uint64_t invoke(uint64_t, uint64_t, uint64_t, uint64_t);
extern uint64_t read_window(void);
extern void on_fault(void);
extern uint64_t extent(void);
extern const volatile uint64_t far_constant;
extern volatile uint64_t far_data;
#if defined(DISPLAY_PROBE) && (defined(__aarch64__) || defined(__x86_64__))
extern uint64_t vector_read(uint64_t);
extern void vector_write(uint64_t);
#else
static inline uint64_t vector_read(uint64_t unused) { (void)unused; return 1; }
static inline void vector_write(uint64_t unused) { (void)unused; }
#endif

#define LOW_STACK ((volatile uint64_t *)(uintptr_t)0x5a0000)

static int full_extent(uint64_t value) {
    if (extent() != far_constant || far_constant != 73 || far_data != 18 || *LOW_STACK) return 0;
    far_data = value;
    *LOW_STACK = ~value;
    return 1;
}

static int intact(uint64_t value) {
    return far_data == value && *LOW_STACK == ~value;
}

static _Noreturn void stop(int result) {
    for (;;) (void)invoke(4, 3, result, 0);
}

#ifdef CLIENT
static void print(const char *s) {
    for (; *s; ++s) if (invoke(4, 1, *s, 0)) stop(30);
}

#define CHECK(c) do { if (!(c)) { print("failed " #c "\n"); stop(31); } } while (0)

_Noreturn void task(void) {
    CHECK(vector_read(0));
    vector_write(1);
    CHECK(!*PRIVATE && full_extent(COOKIE));
    *PRIVATE = COOKIE;
    uint64_t cap = invoke(1, 0, 3, 0);
    CHECK(cap == 129 && invoke(3, cap, 5, 0) == 13);
    CHECK(!invoke(2, cap, (uintptr_t)WINDOW, 3));
    CHECK(!invoke(3, cap, 5, 0) && invoke(3, cap, 9, 128) == 13);
    *WINDOW = COOKIE;
#ifdef DISPLAY_PROBE
    volatile uint32_t *screen = (volatile uint32_t *)(uintptr_t)0x800000;
    for (unsigned i = 0; i < 1024*512; ++i) {
        CHECK(!screen[i]);
        screen[i] = 0x120000 | (((i >> 10) & 255) << 8) | (i & 255);
    }
#endif
    CHECK(invoke(5, 2, 0, 0) == 13 && invoke(5, 3, 1, 0) == 13);
    CHECK(invoke(5, 1, DELIVERED, 0) == 13);
    // Both tasks must be runnable during a timer interrupt. Never
    // voluntarily yield until the board has actually preempted a task.
    while (invoke(5, 4, 2, 0) == DELIVERED) {}
    for (uint64_t i = 0; i < 4; ++i) {
#ifdef INSPECT_PROBE
        CHECK(!invoke(4, 4, (uintptr_t)on_fault, 0) && read_window());
#endif
        CHECK(invoke(5, 1, i, 0) == (DELIVERED | (COOKIE ^ i)));
        CHECK(vector_read(1));
        CHECK(*PRIVATE == COOKIE && *WINDOW == COOKIE && intact(COOKIE));
        CHECK(!invoke(2, cap, (uintptr_t)WINDOW, 0));
        CHECK(!invoke(4, 5, 0, 0));
        CHECK(!invoke(2, cap, (uintptr_t)WINDOW, 3));
    }
    CHECK(invoke(5, 4, 3, 0) == (DELIVERED | 4));
    CHECK(invoke(5, 4, 1, 0) >= (DELIVERED | 8));
    CHECK(invoke(5, 4, 0, 0) > DELIVERED);
#ifdef DISPLAY_PROBE
    print("paired  display ready\n");
    uint64_t key;
    do { key = invoke(4, 2, 0, 0); } while (key == UINT64_MAX);
    CHECK(key == 'q');
#endif
    print("paired  4 replies, private pages, window faults, preemption\n");
#ifdef TIMEOUT
    CHECK(invoke(5, 1, 4, 0) == 110);
    print("paired  timer cut off worker\n");
#else
    CHECK(invoke(5, 1, 4, 0) == 32);
    print("paired  unhandled fault closed endpoint\n");
#endif
    CHECK(invoke(5, 1, 5, 0) == 32);
    CHECK(*WINDOW == COOKIE && *PRIVATE == COOKIE);
    stop(0);
}
#else
_Noreturn void task(void) {
    // Ensure a nonempty read-only segment and force a physical interrupt.
    static const volatile uint64_t challenge = COOKIE;
    if (!vector_read(0)) stop(32);
    vector_write(2);
    if (*PRIVATE || !full_extent(~COOKIE)) stop(32);
    *PRIVATE = ~challenge;
    if (invoke(1, 0, 3, 0) != 13 || invoke(2, 129, (uintptr_t)WINDOW, 3) != 13 ||
        invoke(3, 129, 0, 0) != 13 || invoke(3, 129, 5, 0) != 13 ||
        invoke(3, 129, 8, 1) != 13 || invoke(4, 1, '!', 0) != 13 ||
        invoke(4, 2, 0, 0) != 13 || invoke(5, 1, 0, 0) != 13 ||
        invoke(5, 3, 0, 0) != 13 || invoke(5, 4, 0, 0) != 13) stop(33);
    while (!invoke(4, 0, 0, 0)) {}
    for (uint64_t i = 0; i < 4; ++i) {
        if (invoke(5, 2, 0, 0) != (DELIVERED | i)) stop(34);
        if (*PRIVATE != ~COOKIE || !intact(~COOKIE) || invoke(4, 4, (uintptr_t)on_fault, 0) || !read_window()) stop(35);
        if (!vector_read(2) || invoke(5, 3, challenge ^ i, 0)) stop(36);
    }
    if (invoke(5, 2, 0, 0) != (DELIVERED | 4)) stop(37);
#ifdef TIMEOUT
    for (;;) __asm__ volatile ("" ::: "memory");
#else
    // A second fault must terminate the worker. If a consumed upcall
    // ran again, this reply would incorrectly complete the call.
    (void)read_window();
    (void)invoke(5, 3, 99, 0);
    stop(38);
#endif
}
#endif
