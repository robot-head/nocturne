// Display and reflection grant FP and Advanced SIMD. One PE, no nesting.
// FPCR/FPSR and all Q registers are private even across timer traps.
// Use only scratch GPRs whose user values are already in the bank.
.macro vector_context
    mrs x9, ttbr0_el1
    and x9, x9, #0xffffffffffff
    ldr x10, =tables
    sub x9, x9, x10
#ifdef NOCTURNE_ARM16
    lsr x9, x9, #2
#endif
    cbz x9, 1f
    cmp x9, #8, lsl #12
    b.ne stop_bad_mapping
1:
    // Normalize the distance between the roots to eight 4 KiB pages.
    ldr x10, =user_vectors
    add x9, x10, x9, lsr #5
.endm

.macro move_q op
    \op q0, q1, [x9]
    \op q2, q3, [x9, #32]
    \op q4, q5, [x9, #64]
    \op q6, q7, [x9, #96]
    \op q8, q9, [x9, #128]
    \op q10, q11, [x9, #160]
    \op q12, q13, [x9, #192]
    \op q14, q15, [x9, #224]
    \op q16, q17, [x9, #256]
    \op q18, q19, [x9, #288]
    \op q20, q21, [x9, #320]
    \op q22, q23, [x9, #352]
    \op q24, q25, [x9, #384]
    \op q26, q27, [x9, #416]
    \op q28, q29, [x9, #448]
    \op q30, q31, [x9, #480]
.endm

.macro save_vectors
    move_q stp
    mrs x10, fpcr
    mrs x11, fpsr
    str x10, [x9, #512]
    str x11, [x9, #520]
.endm

.macro restore_vectors
    ldr x10, [x9, #512]
    ldr x11, [x9, #520]
    msr fpcr, x10
    msr fpsr, x11
    move_q ldp
.endm

.pushsection .bss,"aw",%nobits
.balign 16
kernel_vectors: .space 528
user_vectors: .space 1024 + 528
.popsection
