// m1n1 supplies x0=physical handoff and x1=byte count. All code
// before the branch to m4_ready is position-independent. No memory
// outside the authenticated image is written before admission.
.section .boot,"ax"
.global _start
_start:
    msr daifset, #15
    mrs x2, CurrentEL
    cmp x2, #8
    b.ne 1f
    mov x2, #(1 << 31)
    msr hcr_el2, x2
    mov x2, #3
    msr cnthctl_el2, x2
    msr cntvoff_el2, xzr
    msr cptr_el2, xzr
    isb
    // SMCR_EL1 cannot grant access that EL2 has denied. Permit ZT0
    // for the nested SME2 guard and cap the streaming length at 512.
    mrs x2, id_aa64pfr1_el1
    ubfx x2, x2, #24, #4
    cmp x2, #2
    b.ne 2f
    mov x2, #(1 << 30)
    orr x2, x2, #3
    msr S3_4_C1_C2_6, x2      // SMCR_EL2.EZT0 and LEN
2:
    mrs x2, sctlr_el1
    bic x2, x2, #1
    bic x2, x2, #4
    bic x2, x2, #0x1000
    msr sctlr_el1, x2
    mov x2, #0x3c5
    msr spsr_el2, x2
    adr x2, 1f
    msr elr_el2, x2
    eret
1:  mrs x2, CurrentEL
    cmp x2, #4
    b.ne m4_decline
    mrs x2, sctlr_el1
    tbnz x2, #0, m4_decline
    tbnz x2, #2, m4_decline
    msr spsel, #1
    adrp x2, stack_top
    add x2, x2, :lo12:stack_top
    mov sp, x2
    adr x2, early_vectors
    msr vbar_el1, x2
    mov x2, #(1 << 20)
    msr cpacr_el1, x2
    isb
    mrs x2, id_aa64mmfr0_el1
    ubfx x3, x2, #20, #4
    sub x3, x3, #1
    cmp x3, #1
    b.hi m4_decline
    and x2, x2, #15
    bl m4_prepare
    cbz x0, m4_decline
#ifdef NOCTURNE_SPRR
    mov x19, x0
    bl nocturne_sprr_init
    cbz x0, m4_decline
    mov x0, x19
#endif
    msr tcr_el1, x0
    mov x0, #0x4ff
    msr mair_el1, x0
    adrp x0, tables
    add x0, x0, :lo12:tables
    orr x0, x0, #(1 << 48)
    msr ttbr0_el1, x0
    isb
    mrs x0, tcr_el1
    ubfx x0, x0, #14, #2
    cmp x0, #2
    b.ne m4_decline
    dsb ishst
    tlbi vmalle1is
    dsb ish
    isb
    mrs x0, sctlr_el1
    orr x0, x0, #1
    orr x0, x0, #4
    orr x0, x0, #0x1000
    orr x0, x0, #(1 << 19)
    ldr x1, =m4_ready
    msr sctlr_el1, x0
    isb
    br x1
.ltorg

.global m4_decline
m4_decline:
#ifdef NOCTURNE_M4_VIRT
    mov x0, #0x09000000
    mov w1, #0x301
    str w1, [x0, #0x30]
    mov w1, #'!'
    str w1, [x0]
    ldr x0, =0x84000008
#ifdef NOCTURNE_TEST_EL2
    smc #0
#else
    hvc #0
#endif
#endif
1:  wfe
    b 1b

// The one identity page also covers the pre-MMU exception table.
.balign 2048
early_vectors:
.rept 16
    b m4_decline
    .space 124
.endr
