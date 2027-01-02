// One synchronous nested SME2 operation before user dispatch. No live
// EL0 vector state, asynchronous interrupts or third requester exist here.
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
    svc #0x5a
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

.balign 2048
.Ltile_vectors:
.rept 4
    b stop_bad_mapping
    .balign 128
.endr
    b .Lnested                  // Synchronous exception at EL1h
    .balign 128
.rept 11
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
