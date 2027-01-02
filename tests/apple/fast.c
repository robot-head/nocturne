#include "fast.h"

#define LOAD(p) __atomic_load_n((p), __ATOMIC_ACQUIRE)
#define STORE(p, v) __atomic_store_n((p), (v), __ATOMIC_RELEASE)
#define REG(a) (*(volatile uint32_t *)(uintptr_t)(a))
#define XN ((1UL << 54) | (1UL << 53))
#define PAGE 16384UL
#define VA 0x20004000UL
#define CHECK(x) do { if (!(x)) nocturne_bad_fiq(); } while (0)

extern char data_start[];
extern int64_t cpu_on(void);
extern void power_off(void);
static uint64_t tables[5][2048] __attribute__((aligned(PAGE)));
static uint64_t frames[2][2048] __attribute__((aligned(PAGE)));
static struct nocturne_fast box[2];
static uint64_t read_now, observed, ready;

static uint64_t leaf(unsigned which)
{
    // nG, accessible, inner-shareable, read-only, privileged.
    return (uintptr_t)&frames[which] | XN | 0xf83;
}

static void translations(unsigned cpu)
{
    if (!cpu) {
        tables[0][0] = (uintptr_t)tables[1] | 3;
        tables[1][0] = (uintptr_t)tables[2] | 3;
        tables[2][0x08000000 >> 25] = 0x08000000 | XN | 0x405;
        tables[2][0x40000000 >> 25] = (uintptr_t)tables[3] | 3;
        tables[2][VA >> 25] = (uintptr_t)tables[4] | 3;
        for (unsigned i = 0; i < 32; i++) {
            uint64_t page = 0x40000000 + i*PAGE;
            tables[3][i] = page | (page < (uintptr_t)data_start ? 0x783 : (XN | 0x703));
        }
        frames[0][0] = 42;
        frames[1][0] = 73;
        tables[4][1] = leaf(0);
    }
    uint64_t cr;
    __asm__ volatile("msr ttbr0_el1, %1\n msr mair_el1, %2\n msr tcr_el1, %3\n isb\n"
                     "dsb ishst\n tlbi vmalle1\n dsb ish\n isb\n mrs %0, sctlr_el1"
                     : "=r"(cr) : "r"((uintptr_t)tables | (9UL << 48)),
                       "r"(0x4ffUL), "r"(0x8090b510UL) : "memory");
    __asm__ volatile("msr sctlr_el1, %0\n isb" :: "r"(cr | 0x81005UL) : "memory");
}

static void group_zero(unsigned cpu)
{
    __asm__ volatile("msr ICC_SRE_EL1, %0\n isb" :: "r"(1UL) : "memory");
    if (!cpu)
        REG(0x08000000) = 0x13;
    uintptr_t base = 0x080a0000 + 0x20000*cpu;
    REG(base + 20) &= ~2u;
    while (REG(base + 20) & 4) {}
    base += 65536;
    REG(base + 0x80) = 0;
    REG(base + 0x400) = 0x80808080;
    REG(base + 0x41c) = 0x80808080;
    REG(base + 0x100) = (1u << 30) | 2;
    __asm__ volatile("dsb sy\n msr ICC_PMR_EL1, %0\n msr ICC_IGRPEN0_EL1, %1\n isb"
                     :: "r"(255UL), "r"(1UL) : "memory");
}

static void serial(const char *s)
{
    while (*s)
        REG(0x09000000) = *s++;
}

void exercise_fast(unsigned cpu)
{
    translations(cpu);
    if (!cpu) {
        REG(0x09000030) = 0;
        REG(0x09000024) = 13;
        REG(0x09000028) = 1;
        REG(0x0900002c) = 0x60;
        REG(0x09000030) = 0x301;
    }
    group_zero(cpu);
    uint64_t freq;
    __asm__ volatile("mrs %0, cntfrq_el0" : "=r"(freq));
    CHECK(!nocturne_fast_online(&box[cpu], cpu ^ 1));
    if (freq != 24000000) {
        CHECK(!nocturne_fast_online(&box[cpu], cpu));
        serial("clock denied\n");
        power_off();
    }
    CHECK(nocturne_fast_online(&box[cpu], cpu));
    CHECK(!nocturne_fast_online(&box[cpu], cpu));
    if (cpu) {
        CHECK(*(volatile uint64_t *)VA == 42);
        STORE(&ready, 1);
        // Hold the first interrupt pending to test a concurrent post.
        while (!LOAD(&read_now)) {}
        __asm__ volatile("msr daifclr, #1\n isb" ::: "memory");
        for (uint64_t step = 1; step <= 64; step++) {
            while (LOAD(&read_now) != step + 1) {}
            CHECK(*(volatile uint64_t *)VA == ((step & 1) ? 73 : 42));
            STORE(&observed, step);
        }
        for (;;)
            __asm__ volatile("wfe");
    }
    CHECK(!nocturne_arm_timer(0) && !nocturne_arm_timer(1UL << 32));
    CHECK(nocturne_arm_timer(24000) && !nocturne_arm_timer(1));
    __asm__ volatile("msr daifclr, #1\n isb" ::: "memory");
    while (!LOAD(&box[0].ticks)) {}
    CHECK(nocturne_arm_timer(24000));
    while (LOAD(&box[0].ticks) != 2) {}
    serial("timer 24 MHz\n");
    CHECK(!nocturne_post(&box[1], 9, VA));
    CHECK(!cpu_on());
    while (!LOAD(&ready)) {}
    CHECK(!nocturne_post(&box[0], 9, VA));
    CHECK(!nocturne_post(&box[1], 0, VA));
    CHECK(!nocturne_post(&box[1], 9, VA + 4096));
    CHECK(!nocturne_done(&box[1], 0));
    for (uint64_t step = 1; step <= 64; step++) {
        tables[4][1] = 0;
        uint64_t ticket = nocturne_post(&box[1], 9, VA);
        CHECK(ticket == step);
        if (step == 1) {
            CHECK(!nocturne_post(&box[1], 9, VA) && !nocturne_done(&box[1], ticket));
            STORE(&read_now, 1);
        }
        while (!nocturne_done(&box[1], ticket)) {}
        CHECK(box[1].operand == ((9UL << 48) | (VA >> 12)));
        tables[4][1] = leaf(step & 1);
        __asm__ volatile("dsb ishst" ::: "memory");
        STORE(&read_now, step + 1);
        while (LOAD(&observed) != step) {}
    }
    serial("64 remote replacements\n");
    power_off();
}
