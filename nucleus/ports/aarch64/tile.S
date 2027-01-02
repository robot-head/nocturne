// Two nested SME2 operations before user dispatch, one under SVC and
// one under the physical timer. Only the outer owner can be preempted.
#include "exception.h"
.arch armv9.2-a+sme2
.text
.globl tile_version
tile_version:
    mrs x0, id_aa64pfr1_el1
    ubfx x0, x0, #24, #4
    ret

.globl tile_startup
tile_startup:
    stp x29, x30, [sp, #-48]!
    stp x19, x20, [sp, #16]
    stp x21, x22, [sp, #32]
    bl tile_version
    cmp x0, #2
    b.ne .Lunsupported
    mrs x19, cpacr_el1
    orr x0, x19, #(1 << 24)      // SME at EL1 only
    orr x0, x0, #(1 << 16)       // shared vector instructions
    msr cpacr_el1, x0
    isb
    mrs x20, smcr_el1
    mov x0, #(1 << 30)           // EZT0
    orr x0, x0, #3               // request at most 512 bits
    msr smcr_el1, x0
    isb
    rdsvl x21, #1
    cmp x21, #64
    b.hi stop_bad_mapping
    cmp x21, #16
    b.lo stop_bad_mapping
    mrs x22, vbar_el1
    adr x0, .Ltile_vectors
    msr vbar_el1, x0
    isb
    mov x0, #0
    bl vesper_hal_tile_entry
    cmp x0, #1
    b.ne stop_bad_mapping
    // Check the wipe before releasing ownership of the streaming bank.
    adr x9, .Lspill
    adr x10, .Lend
1:
    ldp x11, x12, [x9], #16
    orr x11, x11, x12
    cbnz x11, stop_bad_mapping
    cmp x9, x10
    b.lo 1b
    msr vbar_el1, x22
    msr smcr_el1, x20
    isb
    msr cpacr_el1, x19
    isb
    mov x0, x21
    b .Ldone
.Lunsupported:
    mov x0, #0
.Ldone:
    ldp x21, x22, [sp, #32]
    ldp x19, x20, [sp, #16]
    ldp x29, x30, [sp], #48
    ret

.globl tile_svcr
tile_svcr:
    mrs x0, svcr
    ret

.globl tile_begin
tile_begin:
    // Switching streaming mode clears the vector and predicate banks.
    smstop sm
    smstart
    zero {za}
    zero {zt0}
    mrs x0, svcr
    ret

.globl tile_product
tile_product:
    // Four signed byte products in each 32-bit lane of tile zero.
    // The outer owner produces 3*5*4, the inner owner produces 7*5*4.
    mov z0.b, #3
    adr x9, .Louter
    cbz x0, 1f
    mov z0.b, #7
    adr x9, .Linner
1:
    ldr zt0, [x9]
    mov z1.b, #5
    ptrue p0.b
    smopa za0.s, p0/m, p0/m, z0.b, z1.b
    mov x0, #1
    ret

.globl tile_verify
tile_verify:
    // Compare every byte of ZA and ZT0, including the unused tiles.
    adr x9, .Lscratch
    rdsvl x10, #1
    mov w12, #0
1:
    str za[w12, 0], [x9]
    tst w12, #3
    csel w11, w0, wzr, eq
    mov x13, #0
2:
    ldr w14, [x9, x13]
    cmp w14, w11
    b.ne .Lbad
    add x13, x13, #4
    cmp x13, x10
    b.lo 2b
    add w12, w12, #1
    cmp x12, x10
    b.lo 1b
    str zt0, [x9]
    mov x13, #0
3:
    ldr w14, [x9, x13]
    cmp w14, w0
    b.ne .Lbad
    add x13, x13, #4
    cmp x13, #64
    b.lo 3b
    mov x0, #1
    ret
.Lbad:
    mov x0, #0
    ret

.globl tile_save
tile_save:
    // Preserve the streaming Z and P banks as well. FA64 is disabled
    // during this operation so there is no streaming FFR state.
    adr x9, .Lvectors
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    str z\n, [x9, #\n, mul vl]
    .endr
    adr x9, .Lpredicates
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15
    str p\n, [x9, #\n, mul vl]
    .endr
    adr x9, .Lspill
    rdsvl x10, #1
    mov w12, #0
1:
    str za[w12, 0], [x9]
    add x9, x9, x10
    add w12, w12, #1
    cmp x12, x10
    b.lo 1b
    str zt0, [x9]
    mov x0, #1
    ret

.globl tile_leave
tile_leave:
    zero {za}
    zero {zt0}
    cbz x0, .Lstop
    cmp x0, #3
    b.ne .Lbad
    adr x9, .Lspill
    rdsvl x10, #1
    mov w12, #0
1:
    ldr za[w12, 0], [x9]
    add x9, x9, x10
    add w12, w12, #1
    cmp x12, x10
    b.lo 1b
    ldr zt0, [x9]
    adr x9, .Lvectors
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    ldr z\n, [x9, #\n, mul vl]
    .endr
    adr x9, .Lpredicates
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15
    ldr p\n, [x9, #\n, mul vl]
    .endr
    b .Lwipe
.Lstop:
    smstop
.Lwipe:
    adr x9, .Lspill
    adr x10, .Lend
1:
    stp xzr, xzr, [x9], #16
    cmp x9, x10
    b.lo 1b
    mov x0, #1
    ret

.globl tile_trap
tile_trap:
    stp x29, x30, [sp, #-16]!
    svc #0x5a
    cmp x0, #1
    b.ne stop_bad_mapping
    mov x0, #60
    bl tile_verify
    cbz x0, stop_bad_mapping

    // Exercise every lane and predicate, including the ones that
    // aren't used by SMOPA. The inner owner starts with empty banks.
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    mov z\n\().b, #(\n-16)
    .endr
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15
    mov x9, #(\n+1)
    whilelo p\n\().b, xzr, x9
    .endr
    mrs x9, daif
    and x9, x9, #0x3c0
    cmp x9, #0x3c0
    b.ne stop_bad_mapping
    bl arm_timer
#ifdef NOCTURNE_M4
    cbz w0, stop_bad_mapping
#endif
    mrs x10, cntfrq_el0
    mrs x11, cntpct_el0
    add x10, x10, x11
    adr x9, .Lcompleted
    mov x12, #0x5a5a
    mov x15, #0x5b5b
#ifdef NOCTURNE_M4
    msr daifclr, #1
#else
    msr daifclr, #2
#endif
    isb
1:
    ldar x11, [x9]
    cbnz x11, 2f
    isb
    mrs x11, cntpct_el0
    cmp x11, x10
    b.lo 1b
    b stop_bad_mapping
2:
    msr daifset, #3
    isb
    mov x11, #0x5a5a
    cmp x12, x11
    b.ne stop_bad_mapping
    mov x11, #0x5b5b
    cmp x15, x11
    b.ne stop_bad_mapping
    mrs x11, cntp_ctl_el0
    tbnz x11, #0, stop_bad_mapping
    mrs x11, svcr
    cmp x11, #3
    b.ne stop_bad_mapping
    adr x9, .Lscratch
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15
    str xzr, [x9]
    str p\n, [x9]
    ldr x10, [x9]
    mov x11, #((1 << (\n+1))-1)
    cmp x10, x11
    b.ne stop_bad_mapping
    .endr
    ptrue p7.b
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    cmpne p6.b, p7/z, z\n\().b, #(\n-16)
    ptest p7, p6.b
    b.ne stop_bad_mapping
    .endr
    ldp x29, x30, [sp], #16
    mov x0, #1
    ret

.Lnested:
    mrs x9, esr_el1
    ldr x10, =0x5600005a
    cmp x9, x10
    b.ne stop_bad_mapping
    // tile_trap is a normal call. The C ABI callee saves are preserved
    // by the nested function. ERET restores PSTATE and the return PC.
    stp x29, x30, [sp, #-16]!
    mov x0, #1
    bl vesper_hal_tile_entry
    ldp x29, x30, [sp], #16
    eret

.Lpreempt:
    // No call-site convention applies to an interrupt. Preserve every
    // interrupted GPR and the full exception and floating point controls.
    exception_enter
    mrs x0, fpcr
    mrs x1, fpsr
    stp x0, x1, [sp, #-16]!
    mrs x0, cntp_ctl_el0
    and x0, x0, #7
    cmp x0, #5
    b.ne stop_bad_mapping
#ifdef NOCTURNE_M4
    bl nocturne_handle_fiq
    cbz w0, stop_bad_mapping
#else
    mrs x0, ICC_IAR1_EL1
    cmp x0, #30
    b.ne stop_bad_mapping
    msr cntp_ctl_el0, xzr
    isb
    dsb sy
    msr ICC_EOIR1_EL1, x0
    isb
#endif
    mov x0, #1
    bl vesper_hal_tile_entry
    cmp x0, #1
    b.ne stop_bad_mapping
    adr x0, .Lcompleted
    ldr x1, [x0]
    cbnz x1, stop_bad_mapping
    mov x1, #1
    stlr x1, [x0]
    ldp x0, x1, [sp], #16
    msr fpcr, x0
    msr fpsr, x1
    exception_return

.balign 2048
.Ltile_vectors:
.rept 4
    b stop_bad_mapping
    .balign 128
.endr
    b .Lnested                  // Synchronous exception at EL1h
    .balign 128
#ifdef NOCTURNE_M4
    b stop_bad_mapping
    .balign 128
    b .Lpreempt                 // FIQ at EL1h
#else
    b .Lpreempt                 // IRQ at EL1h
    .balign 128
    b stop_bad_mapping
#endif
    .balign 128
.rept 9
    b stop_bad_mapping
    .balign 128
.endr

.section .rodata,"a"
.balign 64
.Louter:
    .fill 16, 4, 60
.Linner:
    .fill 16, 4, 140

.bss
.balign 64
.Lspill:   .space 4096 + 64
.Lvectors: .space 32 * 64
.Lpredicates: .space 16 * 8
.Lscratch: .space 64
.Lend:
.Lcompleted: .space 8
