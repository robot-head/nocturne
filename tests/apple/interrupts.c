// RAM-backed bus at a test-only firmware reservation. The adapter only
// sees a mapped base, just as it would for Device-nGnRnE pages on Apple.
#include "aic.h"

#define BUS ((volatile uint32_t *)0x44000000UL)
#define EVENT 0x01010020u

static uint64_t status(void)
{
    uint64_t value;
    __asm__ volatile("mrs %0, daif" : "=r"(value) :: "memory");
    return value;
}

int exercise_interrupts(const struct nocturne_handoff *p)
{
    uint64_t slots[66 * 3];
    struct nocturne_controller c = {0};
    const struct nocturne_aic *a = &p->irq;
    uint64_t sm = a->version == 2 ? 296 : 0x6100;
    uint64_t sc = a->version == 2 ? 296 : 0x6200;
    uint64_t mask = (a->config + 272) / 4;
    uint64_t line = mask + sm / 4 + 1;
    uint64_t clear = mask + 2 + sc / 4 + 1;
    uint64_t event = p->iack_offset / 4;
    uint64_t saved = status();
    BUS[event] = EVENT;
    BUS[a->cap0 / 4] = 0x1000021;
    BUS[a->maxnumirq / 4] = 0x2000040;
    BUS[a->config / 4] = 0xf5;
    BUS[line] = BUS[clear] = 0;
    if (nocturne_aic_init(&c, p, BUS, slots, 197) || BUS[line] ||
        !nocturne_aic_init(&c, p, BUS, slots, 198) ||
        BUS[mask] != UINT32_MAX || BUS[mask + 1] != 1 ||
        BUS[line - 1] != UINT32_MAX || BUS[line] != 1 || BUS[clear] ||
        BUS[a->config / 4] != 0xf5 || BUS[event] != EVENT ||
        nocturne_aic_init(&c, p, BUS, slots, 198))
        return 0;

    struct nocturne_irq irq = {EVENT, 77, 0};
    if (nocturne_aic(&c, IRQ_RECEIVE, &irq) ||
        nocturne_aic(&c, IRQ_BIND, &irq) != 1 || BUS[clear] != 1 || irq.token != 1)
        return 0;
    BUS[clear] = 0;
    c.lock = 1;
    if (nocturne_aic(&c, IRQ_RECEIVE, &irq) != -1 || status() != saved)
        return 0;
    c.lock = 0;
    struct nocturne_irq old = irq;
    BUS[event] = 0x40001; // IPI is routed separately as a FIQ.
    if (nocturne_aic(&c, IRQ_RECEIVE, &irq))
        return 0;
    BUS[event] = EVENT;
    if (nocturne_aic(&c, IRQ_RECEIVE, &irq) != 1 ||
        irq.event != EVENT || irq.owner != 77 || irq.token != 2 ||
        nocturne_aic(&c, IRQ_RECEIVE, &irq) ||
        nocturne_aic(&c, IRQ_COMPLETE, &old))
        return 0;
    irq.owner = 78;
    if (nocturne_aic(&c, IRQ_COMPLETE, &irq) || BUS[clear])
        return 0;
    irq.owner = 77;
    if (nocturne_aic(&c, IRQ_COMPLETE, &irq) != 1 || BUS[clear] != 1 ||
        nocturne_aic(&c, IRQ_COMPLETE, &irq))
        return 0;
    BUS[line] = 0;
    if (nocturne_aic(&c, IRQ_DETACH, &irq) != 1 || BUS[line] != 1 ||
        nocturne_aic(&c, IRQ_RECEIVE, &irq))
        return 0;
    old.token = 0;
    return nocturne_aic(&c, IRQ_BIND, &old) == 1 && old.token == 3 &&
           !nocturne_aic(&c, IRQ_DETACH, &irq) && status() == saved;
}
