#include "aic.h"
#include "../abi/slice.h"

extern uint64_t vesper_apple_register_map(const struct slice *);
extern uint64_t vesper_apple_controller(const struct slice *, uint64_t, uint64_t,
                                         const struct slice *);
extern uint64_t vesper_apple_irq(const struct slice *, const struct slice *,
                                 const struct slice *, const struct slice *);

static inline void sync_device(void)
{
    __asm__ volatile("dsb sy" ::: "memory");
}

bool nocturne_aic_init(struct nocturne_controller *c, const struct nocturne_handoff *p,
                       volatile uint32_t *mapped, uint64_t *slots, uint64_t words)
{
    if (!c || c->registers || !p || !mapped || !slots ||
        ((uintptr_t)mapped & 3) || ((uintptr_t)slots & 7) || p->magic != NOCTURNE_M4_MAGIC)
        return false;
    const uint64_t len = offsetof(struct nocturne_handoff, extents);
    const struct allocation header = {len, len, (uintptr_t)p};
    const struct slice packet = {&header, 0, len};
    if (!vesper_apple_register_map(&packet))
        return false;
    const uint32_t cap = mapped[p->irq.cap0 / 4];
    const uint32_t max = mapped[p->irq.maxnumirq / 4];
    VIEW(plan, c->plan);
    uint64_t n = vesper_apple_controller(&packet, cap, max, &plan);
    if (!n || words < n * 3)
        return false;

    // Quiesce every implemented line without reading IACK or changing
    // IRQ_CFG. Write one to mask. Leave non-implemented bits untouched.
    uint64_t mask = c->plan[5] + 4 * c->plan[4] + c->plan[4] / 4;
    for (uint64_t die = 0; die < c->plan[2]; die++) {
        uint64_t first = (mask + die * c->plan[7]) / 4;
        for (uint64_t i = 0; i < c->plan[3]; i += 32) {
            uint64_t left = c->plan[3] - i;
            mapped[first + i / 32] = left >= 32 ? UINT32_MAX : (1u << left) - 1;
        }
    }
    for (uint64_t i = 0; i < n * 3; i++)
        slots[i] = 0;
    sync_device();
    c->slots = slots;
    c->words = n * 3;
    c->lock = 0;
    c->registers = mapped;
    return true;
}

int nocturne_aic(struct nocturne_controller *c, enum nocturne_op op, struct nocturne_irq *irq)
{
    if (!c || !c->registers || !irq)
        return 0;
    uint64_t saved, masked;
    __asm__ volatile("mrs %0, daif\n msr daifset, #3\n mrs %1, daif"
                     : "=r"(saved), "=r"(masked) :: "memory");
    int result = -1;
    // Avoid spinning in an exception. A contended RECEIVE consumes
    // nothing, so the line can retrigger once the owner releases.
    if (!__atomic_exchange_n(&c->lock, 1, __ATOMIC_ACQUIRE)) {
        uint64_t request[5] = {op, 0, 0, 0, masked};
        uint64_t answer[4];
        if (op == IRQ_RECEIVE) {
            request[1] = c->registers[c->plan[1] / 4];
            sync_device();
        } else {
            request[1] = irq->event;
            request[2] = irq->owner;
            request[3] = irq->token;
        }
        VIEW(plan, c->plan);
        VIEW(input, request);
        VIEW(output, answer);
        const struct allocation data = {c->words, c->words, (uintptr_t)c->slots};
        const struct slice state = {&data, 0, c->words};
        uint64_t action = vesper_apple_irq(&plan, &state, &input, &output);
        result = 0;
        if (action == 1 || action == 2) {
            // A device's source must be cleared before COMPLETE.
            // Publish the new owner before exposing the unmask.
            if (action == 1) {
                sync_device();
                c->registers[answer[0] / 4] = (uint32_t)answer[1];
                sync_device();
            }
            *irq = (struct nocturne_irq){request[1], answer[2], answer[3]};
            result = 1;
        }
        __atomic_store_n(&c->lock, 0, __ATOMIC_RELEASE);
    }
    __asm__ volatile("msr daif, %0" :: "r"(saved) : "memory");
    return result;
}
