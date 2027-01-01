// A paired controller and guest test for one-page I/O. The serial shell
// and kernels never include this fixture.
#include <stdint.h>
extern uint64_t invoke(uint64_t, uint64_t, uint64_t, uint64_t);
#define FRAME ((volatile uint8_t *)(uintptr_t)0x480000)
#define DO(op, n) invoke(3, cap, op, n)
#define CHECK(c) do { if (!(c)) fail(#c); } while (0)
static void say(const char *s) {
    for (; *s; ++s) invoke(4, 1, *s, 0);
}
static _Noreturn void fail(const char *why) {
    say("volume assertion failed ");
    say(why);
    say("\n");
    for (;;) invoke(4, 3, 1, 0);
}

_Noreturn void task(void) {
    uint64_t cap = invoke(1, 0, 3, 0);
    CHECK(cap == 129);
    CHECK(DO(4, 0) == 13 && DO(2, 0) == 13);
    CHECK(!invoke(2, cap, (uintptr_t)FRAME, 3));
    CHECK(invoke(3, cap + 1, 4, 0) == 13);
    CHECK(DO(4, 1) == 13 && DO(5, 0) == 13);
    CHECK(DO(0, 0) == 13 && DO(1, 0) == 13);
    CHECK(DO(2, 4096) == 13 && DO(3, UINT64_MAX) == 13);
#ifdef NO_VOLUME
    CHECK(DO(4, 0) == 13 && DO(2, 0) == 13 && DO(3, 0) == 13);
    say("volume absent\n");
#else
    uint64_t info = DO(4, 0);
    CHECK((info & ~UINT64_C(0x8000)) == 0x4f580020);
    CHECK(DO(2, 32) == 13 && DO(3, 32) == 13);
    for (unsigned n = 0; n < 32; ++n) {
        CHECK(!DO(2, n));
        for (unsigned i = 0; i < 4096; ++i)
            CHECK(FRAME[i] == (uint8_t)(n * 17 + i * 31));
    }
    for (unsigned i = 0; i < 4096; ++i) FRAME[i] = (uint8_t)(i * 13 + 9);
    if (info & 0x8000) {
        CHECK(!DO(3, 21));
        CHECK(!DO(2, 0) && FRAME[0] == 0);
        CHECK(!DO(2, 21));
        for (unsigned i = 0; i < 4096; ++i)
            CHECK(FRAME[i] == (uint8_t)(i * 13 + 9));
        say("volume write flushed\n");
    } else {
        CHECK(DO(3, 21) == 13);
        say("volume read only\n");
    }
#endif
    CHECK(!invoke(2, cap, (uintptr_t)FRAME, 0));
    CHECK(DO(4, 0) == 13 && DO(2, 0) == 13);
    for (;;) invoke(4, 3, 0, 0);
}
