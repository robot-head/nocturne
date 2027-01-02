// AIC v2/v3. All storage and the Device mapping belong to EL1.
#pragma once
#include <stdbool.h>
#include "handoff.h"

struct nocturne_controller {
    volatile uint32_t *registers;
    uint64_t plan[9], *slots, words;
    uint32_t lock;
};

// 'event' is die << 24 | 1 << 16 | line. Owner is a kernel-resolved
// endpoint. Carry the latest returned token back on COMPLETE or DETACH.
struct nocturne_irq {
    uint64_t event, owner, token;
};

enum nocturne_op {
    IRQ_BIND = 1, IRQ_RECEIVE, IRQ_COMPLETE, IRQ_DETACH,
};

// Once only, before enabling interrupts. The record passed admission.
// 'mapped' covers exactly the authorized AIC window. Reserve three words
// of private storage per implemented line on each die.
bool nocturne_aic_init(struct nocturne_controller *c, const struct nocturne_handoff *p,
                       volatile uint32_t *mapped, uint64_t *slots, uint64_t words);

// 1 on success, 0 for spurious, unbound or denied, -1 to retry later.
// RECEIVE is the only operation with permission to read IACK.
int nocturne_aic(struct nocturne_controller *c, enum nocturne_op op,
                 struct nocturne_irq *irq);
