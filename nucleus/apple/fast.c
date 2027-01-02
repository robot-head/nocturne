// EL1 fast interrupts. Compile with -mgeneral-regs-only. Only the send
// path calls Vesper. The FIQ preserves any live vector and tile state.
#include "fast.h"
#include "../abi/slice.h"

extern uint64_t vesper_apple_shootdown(uint64_t, uint64_t, uint64_t, uint64_t,
                                      const struct slice *);

#define LOAD(ptr) __atomic_load_n((ptr), __ATOMIC_ACQUIRE)
#define STORE(ptr, value) __atomic_store_n((ptr), (value), __ATOMIC_RELEASE)

static inline struct nocturne_fast *current(void)
{
    struct nocturne_fast *local;
    __asm__ volatile("mrs %0, tpidr_el1" : "=r"(local));
    return local;
}

bool nocturne_fast_online(struct nocturne_fast *box, uint64_t affinity)
{
    uint64_t freq, id, flags;
    __asm__ volatile("mrs %0, cntfrq_el0\n mrs %1, mpidr_el1\n mrs %2, daif"
                     : "=r"(freq), "=r"(id), "=r"(flags));
    if (freq != 24000000 || !(flags & 64) || !box || affinity > 0xffff ||
        (id & 0xff00ffffffULL) != affinity || LOAD(&box->online))
        return false;
    __asm__ volatile("msr cntp_ctl_el0, xzr\n msr tpidr_el1, %0\n isb"
                     :: "r"(box) : "memory");
    box->mpidr = affinity;
    STORE(&box->online, 1);
    return true;
}

bool nocturne_arm_timer(uint64_t ticks)
{
    uint64_t now, ctl;
    if (!ticks || ticks > UINT32_MAX)
        return false;
    __asm__ volatile("isb\n mrs %0, cntpct_el0\n mrs %1, cntp_ctl_el0"
                     : "=r"(now), "=r"(ctl) :: "memory");
    if ((ctl & 1) || now > UINT64_MAX - ticks)
        return false;
    __asm__ volatile("msr cntp_cval_el0, %0\n isb\n msr cntp_ctl_el0, %1\n isb"
                     :: "r"(now + ticks), "r"(1UL) : "memory");
    return true;
}

uint64_t nocturne_post(struct nocturne_fast *target, uint64_t asid, uint64_t va)
{
    struct nocturne_fast *self = current();
    if (!self || !target || !LOAD(&target->online) || !LOAD(&self->online))
        return 0;
    uint64_t command[2];
    VIEW(output, command);
    uint64_t route = vesper_apple_shootdown(self->mpidr, target->mpidr, asid, va, &output);
    if (!route || __atomic_exchange_n(&target->posting, 1, __ATOMIC_ACQUIRE))
        return 0;
    uint64_t epoch = LOAD(&target->sent);
    uint64_t result = 0;
    if (epoch < UINT64_MAX && LOAD(&target->done) == epoch) {
        // Publish the PTE break before the request. The outstanding
        // ticket excludes re-use of the operand until acknowledged.
        __asm__ volatile("dsb ishst" ::: "memory");
        target->operand = command[1];
        result = epoch + 1;
        STORE(&target->sent, result);
        __asm__ volatile("dsb ishst" ::: "memory");
        nocturne_notify(route, command[0]);
    }
    STORE(&target->posting, 0);
    return result;
}

bool nocturne_done(const struct nocturne_fast *target, uint64_t ticket)
{
    return ticket && target && LOAD(&target->done) >= ticket;
}

bool nocturne_handle_fiq(void)
{
    struct nocturne_fast *box = current();
    uint64_t claim = nocturne_claim();
    uint64_t ctl;
    __asm__ volatile("mrs %0, cntp_ctl_el0" : "=r"(ctl));
    if ((ctl & 7) == 5) {
        __asm__ volatile("msr cntp_ctl_el0, xzr\n isb" ::: "memory");
        STORE(&box->ticks, LOAD(&box->ticks) + 1);
    }
    if (claim & 1) {
        uint64_t epoch = LOAD(&box->sent);
        if (epoch != LOAD(&box->done)) {
            __asm__ volatile("dsb ishst\n tlbi vae1, %0\n dsb ish\n isb"
                             :: "r"(box->operand) : "memory");
            STORE(&box->done, epoch);
        }
    } else if ((ctl & 7) != 5) {
        nocturne_bad_fiq();
    }
    nocturne_finish(claim);
    __asm__ volatile("sev" ::: "memory");
    return (ctl & 7) == 5;
}
