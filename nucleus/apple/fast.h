#pragma once
#include <stdbool.h>
#include <stdint.h>

// One zero-initialized, permanently pinned mailbox per online core.
// The target publishes done only after local TLBI and the completion
// barriers. Do not recycle a page until every target has acknowledged.
struct nocturne_fast {
    uint64_t mpidr, sent, done, operand, ticks;
    uint32_t online, posting;
} __attribute__((aligned(128)));

bool nocturne_fast_online(struct nocturne_fast *box, uint64_t affinity);
bool nocturne_arm_timer(uint64_t ticks);
uint64_t nocturne_post(struct nocturne_fast *target, uint64_t asid, uint64_t va);
bool nocturne_done(const struct nocturne_fast *target, uint64_t ticket);
void nocturne_fiq(void);
bool nocturne_handle_fiq(void);

// Architecture hooks. The low bit of claim indicates a fast IPI.
// The timer's level is sampled independently so both may be serviced.
void nocturne_notify(uint64_t route, uint64_t destination);
uint64_t nocturne_claim(void);
void nocturne_finish(uint64_t claim);
__attribute__((noreturn)) void nocturne_bad_fiq(void);
