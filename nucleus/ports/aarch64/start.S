// QEMU virt, one PE, GICv3 and a physical EL1 timer. Enter with the MMU
// off. The final TTBR0 uses 4 or 16 KiB granules and a 48-bit VA.
#if defined(NOCTURNE_DISPLAY) || defined(NOCTURNE_REFLECT)
#include "vector.h"
#endif
.pushsection .bss,"aw",%nobits
.balign 8
thread_pointers: .space 16
.popsection

// TPIDR_EL0 is writable from user mode. Select the bank using TTBR0,
// not the user-supplied pointer. Covers both 4 and 16 KiB roots.
.macro thread_bank
    mrs x9, ttbr0_el1
    and x9, x9, #0xffffffffffff
#ifdef NOCTURNE_M4
    ldr x10, =m4_tables_pa
    ldr x10, [x10]
#else
    ldr x10, =tables
#endif
    sub x9, x9, x10
#ifdef NOCTURNE_ARM16
    lsr x9, x9, #17
#else
    lsr x9, x9, #15
#endif
    cmp x9, #2
    b.hs stop_bad_mapping
    ldr x10, =thread_pointers
.endm
#ifdef NOCTURNE_M4
.text
.global m4_ready
m4_ready:
    ldr x0, =stack_top
    mov sp, x0
    ldr x0, =vectors
    msr vbar_el1, x0
    isb
    bl m4_online
    cbz w0, stop_bad_mapping
#else
.section .boot,"ax"
.globl _start
_start:
    msr daifset, #15
    mrs x0, CurrentEL
    cmp x0, #8
    b.ne 1f
    mov x0, #(1 << 31)
    msr hcr_el2, x0
    mov x0, #3
    msr cnthctl_el2, x0
    msr cntvoff_el2, xzr
    msr cptr_el2, xzr
    mov x0, #0x3c5
    msr spsr_el2, x0
    adr x0, 1f
    msr elr_el2, x0
    eret
1:
    msr spsel, #1
    ldr x0, =stack_top
    mov sp, x0
    ldr x0, =vectors
    msr vbar_el1, x0
#ifdef NOCTURNE_ARM16
    mrs x0, id_aa64mmfr0_el1
    ubfx x0, x0, #20, #4      // TGran16 or TGran16+LPA2
    sub x0, x0, #1
    cmp x0, #1
    b.hi stop_bad_mapping
#endif
#if defined(NOCTURNE_DISPLAY) || defined(NOCTURNE_REFLECT)
    mov x0, #(3 << 20)         // FP/SIMD at EL0, SVE and SME disabled
#else
    mov x0, #(1 << 20)         // FP/SIMD only at EL1
#endif
    msr cpacr_el1, x0
    isb
    ldr x0, =bss_begin
    ldr x1, =stack_top
    bl zero
    ldr x0, =user_clear
    ldr x1, =user_limit
    bl zero
#ifdef WORKER_TEXT
    ldr x0, =worker_clear
    ldr x1, =worker_limit
    bl zero
#endif
    bl overlay_supported
    cbz x0, 2f
    // TCR2_EL1.E0POE enables overlay indices for EL0 only. Leave key 0
    // unrestricted by POR_EL0, subject to normal AP and UXN checks.
    mov x0, #4
    msr S3_0_C2_C0_3, x0
    isb
    mov x0, #7
    bl write_overlay
2:
    ldr x0, =tables
    ldr x1, =kernel_base
    ldr x2, =text_end
    ldr x3, =ro_end
    ldr x4, =stack_guard
    ldr x5, =stack_top
    bl vesper_hal_prepare
    cbnz x0, stop_bad_mapping
#ifdef NOCTURNE_DISPLAY
    bl enable_output
    cbz x0, stop_bad_mapping
#endif

    ldr x0, =tables
    mov x1, #(1 << 48)
    orr x0, x0, x1
    msr ttbr0_el1, x0
    mov x0, #0x4ff             // 0=WBWA, 1=Device-nGnRE
    msr mair_el1, x0
#ifdef NOCTURNE_ARM16
    ldr x0, =0x8090b510        // TG0=10, 16 KiB
#else
    ldr x0, =0x80903510        // EPD1, T0SZ=16, inner-shareable WBWA
#endif
    msr tcr_el1, x0
    isb
#ifdef NOCTURNE_ARM16
    mrs x0, tcr_el1
    ubfx x0, x0, #14, #2
    cmp x0, #2
    b.ne stop_bad_mapping
#endif
    dsb ishst
    tlbi vmalle1is
    dsb ish
    isb
    mrs x0, sctlr_el1
    orr x0, x0, #1
    orr x0, x0, #4
    orr x0, x0, #0x1000
    orr x0, x0, #(1 << 19)    // WXN
    msr sctlr_el1, x0
    isb
#endif
#if !defined(NOCTURNE_M4) || defined(NOCTURNE_M4_VIRT)
    // PL011 reference clock 24 MHz, 115200 8N1, no UART interrupts.
    mov x0, #0x09000000
    str wzr, [x0, #0x30]
    mov w1, #13
    str w1, [x0, #0x24]
    mov w1, #1
    str w1, [x0, #0x28]
    mov w1, #0x60
    str w1, [x0, #0x2c]
    mov w1, #0x301
    str w1, [x0, #0x30]
    dsb sy
#endif
    ldr x0, =greeting
    bl puts
    bl clock_init
#ifdef NOCTURNE_ARM16
    bl tile_startup
    cbz x0, 4f
    mov x5, x0
    ldr x0, =tile_ready
    bl puts
    ldr x0, =svl128
    cmp x5, #16
    b.eq 5f
    ldr x0, =svl256
    cmp x5, #32
    b.eq 5f
    ldr x0, =svl512
    cmp x5, #64
    b.ne stop_bad_mapping
    b 5f
4:
    ldr x0, =tile_absent
5:
    bl puts
#endif
    bl overlay_supported
    cbz x0, 3f
    ldr x0, =active
    bl puts
3:
    bl arm_timer
#ifdef NOCTURNE_M4
    cbz w0, stop_bad_mapping
    ldr x0, =m4_donation
    ldr x0, [x0]
#else
    ldr x0, =window_frame
    lsr x0, x0, #12
#endif
    bl vesper_hal_boot_entry
    cbnz x0, stop_bad_mapping
    ldr x0, =passed
    bl puts
    b off

zero:
    stp xzr, xzr, [x0], #16
    cmp x0, x1
    b.lo zero
    ret

.globl overlay_supported
overlay_supported:
#ifdef NOCTURNE_SPRR
    mov x0, #2
#elif defined(NOCTURNE_ARM16)
    mov x0, #0
#else
    mrs x0, S3_0_C0_C7_3        // ID_AA64MMFR3_EL1.S1POE
    ubfx x0, x0, #16, #4
    cmp x0, #1
    cset x0, eq
#endif
    ret

.globl read_overlay
read_overlay:
#ifdef NOCTURNE_SPRR
    b nocturne_sprr_read
#else
    mrs x0, S3_3_C10_C2_4       // POR_EL0
    ret
#endif

.globl write_overlay
write_overlay:
#ifdef NOCTURNE_SPRR
    b nocturne_sprr_write
#else
    msr S3_3_C10_C2_4, x0
    isb
    ret
#endif

.globl console_profile
console_profile:
#ifdef NOCTURNE_M4_VIRT
    mov x0, #0x302
    ret
#elif defined(NOCTURNE_M4)
    mov x0, #0x202
    ret
#endif
.globl architecture
architecture:
#ifdef NOCTURNE_ARM16
    mov x0, #0x102
#else
    mov x0, #2
#endif
    ret

.globl install
install:
    cmp x0, #13
    b.hs stop_bad_mapping
#ifdef NOCTURNE_ARM16
    cmp x1, #2048
    b.hs stop_bad_mapping
    // Also used while the Apple raw image is running at its physical
    // load address, before TTBR0 maps the linked kernel addresses.
    adrp x3, tables
    add x3, x3, :lo12:tables
    add x3, x3, x0, lsl #14
#else
    cmp x1, #512
    b.hs stop_bad_mapping
    ldr x3, =tables
    add x3, x3, x0, lsl #12
#endif
    str x2, [x3, x1, lsl #3]
    ret

.globl invalidate
invalidate:
    dsb ishst
    tlbi vae1is, x0
    dsb ish
    isb
    ret

// PL011 UARTFR.RXFE. One sample per trap. Preserve byte 0xff.
.globl poll_byte
poll_byte:
    mov x1, #0x09000000
#if defined(NOCTURNE_M4) && !defined(NOCTURNE_M4_VIRT)
    ldr w2, [x1, #0x10]       // UTRSTAT.RXD
    tbz w2, #0, .Lno_input
    ldr w0, [x1, #0x24]       // URXH
    and w0, w0, #255
#else
    ldr w2, [x1, #24]
    tbnz w2, #4, .Lno_input
    ldr w0, [x1]
    and w0, w0, #255
#endif
    ret
.Lno_input:
    mov x0, #-1
    ret

.globl put_byte
put_byte:
    mov x1, #0x09000000
1:
#if defined(NOCTURNE_M4) && !defined(NOCTURNE_M4_VIRT)
    ldr w2, [x1, #0x10]       // UTRSTAT.TXBE
    tbz w2, #1, 1b
    str w0, [x1, #0x20]       // UTXH
#else
    ldr w2, [x1, #24]
    tbnz w2, #5, 1b
    str w0, [x1]
#endif
    ret

puts:
    mov x3, x30
    mov x4, x0
1:
    ldrb w0, [x4], #1
    cbz w0, 2f
    bl put_byte
    b 1b
2:
    br x3

.globl stop_bad_mapping
#ifdef NOCTURNE_M4
.globl nocturne_bad_fiq, exit, write
exit:
write:
nocturne_bad_fiq:
    mrs x0, sctlr_el1
    tbz x0, #0, m4_decline
#endif
stop_bad_mapping:
    msr daifset, #15
    mov x0, #'!'
    bl put_byte
off:
    dsb sy
#if !defined(NOCTURNE_M4) || defined(NOCTURNE_M4_VIRT)
    ldr x0, =0x84000008
#ifdef NOCTURNE_TEST_EL2
    smc #0
#else
    hvc #0                     // PSCI SYSTEM_OFF
#endif
#endif
1:
    wfi
    b 1b

clock_init:
#if !defined(NOCTURNE_M4) || defined(NOCTURNE_M4_VIRT)
    mov x0, #1
    msr ICC_SRE_EL1, x0
    isb
    ldr x0, =0x08000000
    mov w1, #0x13
    str w1, [x0]               // distributor, single security state
    ldr x0, =0x080a0000
    ldr w1, [x0, #20]
    bic w1, w1, #2
    str w1, [x0, #20]
1:
    ldr w1, [x0, #20]
    tbnz w1, #2, 1b
    add x0, x0, #65536
    mov w1, #(1 << 30)         // nonsecure physical timer, PPI 30
#ifdef NOCTURNE_M4_VIRT
    str wzr, [x0, #0x80]       // Group 0 delivers physical timer as FIQ
#else
    str w1, [x0, #0x80]
#endif
    mov w2, #128
    strb w2, [x0, #0x41e]
    str w1, [x0, #0x100]
    dsb sy
    mov x0, #255
    msr ICC_PMR_EL1, x0
    mov x0, #1
#ifdef NOCTURNE_M4_VIRT
    msr ICC_IGRPEN0_EL1, x0
#else
    msr ICC_IGRPEN1_EL1, x0
#endif
    isb
#endif
    ret

arm_timer:
#ifdef NOCTURNE_M4
    ldr x0, =93750             // 24 MHz / 256
    b nocturne_arm_timer
#else
    mrs x0, cntfrq_el0
    lsr x0, x0, #8
    msr cntp_tval_el0, x0
    mov x0, #1
    msr cntp_ctl_el0, x0
    isb
    ret
#endif

// Preserve the EL1 callee saves and the context pointer on the privileged
// stack. User x2 occupies slot 31 because slot 2 is the cross-port SP.
.globl run_user
run_user:
    cmp x1, #36
    b.ne stop_bad_mapping
    stp x19, x20, [sp, #-112]!
    stp x21, x22, [sp, #16]
    stp x23, x24, [sp, #32]
    stp x25, x26, [sp, #48]
    stp x27, x28, [sp, #64]
    stp x29, x30, [sp, #80]
    str x0, [sp, #96]
    thread_bank
    ldr x10, [x10, x9, lsl #3]
    msr tpidr_el0, x10
#if defined(NOCTURNE_DISPLAY) || defined(NOCTURNE_REFLECT)
    ldr x9, =kernel_vectors
    save_vectors
    vector_context
    restore_vectors
#endif
    mov x30, x0
    ldr x0, [x30, #16]
    msr sp_el0, x0
    ldp x0, x1, [x30, #256]
    msr elr_el1, x0
    and x1, x1, #0xf0000000   // only NZCV survives, always EL0t
#ifdef NOCTURNE_M4
    mov x0, #0x380             // FIQ enabled, external IRQ masked
#else
    mov x0, #0x340
#endif
    orr x1, x1, x0
    msr spsr_el1, x1
    ldp x0, x1, [x30]
    ldr x2, [x30, #248]
    ldp x3, x4, [x30, #24]
    ldp x5, x6, [x30, #40]
    ldp x7, x8, [x30, #56]
    ldp x9, x10, [x30, #72]
    ldp x11, x12, [x30, #88]
    ldp x13, x14, [x30, #104]
    ldp x15, x16, [x30, #120]
    ldp x17, x18, [x30, #136]
    ldp x19, x20, [x30, #152]
    ldp x21, x22, [x30, #168]
    ldp x23, x24, [x30, #184]
    ldp x25, x26, [x30, #200]
    ldp x27, x28, [x30, #216]
    ldp x29, x30, [x30, #232]
    eret

.ltorg
.balign 2048
vectors:
#ifdef NOCTURNE_M4
    .rept 6
        b stop_bad_mapping
        .space 124
    .endr
    b nocturne_fiq
    .space 124
    b stop_bad_mapping
    .space 124
    b el0_sync
    .space 124
    b stop_bad_mapping
    .space 124
    b el0_irq
    .space 124
    .rept 5
        b stop_bad_mapping
        .space 124
    .endr
#else
    .rept 8
        b stop_bad_mapping
        .space 124
    .endr
    b el0_sync
    .space 124
    b el0_irq
    .space 124
    .rept 6
        b stop_bad_mapping
        .space 124
    .endr
#endif

el0_sync:
    stp x0, x1, [sp, #-16]!
    mov x1, #0
    b saved
el0_irq:
    stp x0, x1, [sp, #-16]!
    mov x1, #1
saved:
    ldr x0, [sp, #112]
    str x2, [x0, #248]
    stp x3, x4, [x0, #24]
    stp x5, x6, [x0, #40]
    stp x7, x8, [x0, #56]
    stp x9, x10, [x0, #72]
    stp x11, x12, [x0, #88]
    stp x13, x14, [x0, #104]
    stp x15, x16, [x0, #120]
    stp x17, x18, [x0, #136]
    stp x19, x20, [x0, #152]
    stp x21, x22, [x0, #168]
    stp x23, x24, [x0, #184]
    stp x25, x26, [x0, #200]
    stp x27, x28, [x0, #216]
    stp x29, x30, [x0, #232]
    ldp x2, x3, [sp], #16
    stp x2, x3, [x0]
    mrs x2, sp_el0
    str x2, [x0, #16]
    mrs x2, elr_el1
    mrs x3, spsr_el1
    stp x2, x3, [x0, #256]
    mrs x2, esr_el1
    mrs x3, far_el1
    stp x2, x3, [x0, #272]
    thread_bank
    mrs x11, tpidr_el0
    str x11, [x10, x9, lsl #3]
    msr tpidr_el0, xzr
#if defined(NOCTURNE_DISPLAY) || defined(NOCTURNE_REFLECT)
    vector_context
    save_vectors
    ldr x9, =kernel_vectors
    restore_vectors
#endif
    cbz x1, 1f
#ifdef NOCTURNE_M4
    bl nocturne_handle_fiq
    cbz w0, .Lipi
    bl arm_timer
    cbz w0, stop_bad_mapping
.Lipi:
    mov x1, #1
#else
    mrs x2, ICC_IAR1_EL1
    cmp x2, #30
    b.ne stop_bad_mapping
    bl arm_timer
    msr ICC_EOIR1_EL1, x2
    isb
#endif
1:
    mov x0, x1
    ldp x29, x30, [sp, #80]
    ldp x27, x28, [sp, #64]
    ldp x25, x26, [sp, #48]
    ldp x23, x24, [sp, #32]
    ldp x21, x22, [sp, #16]
    ldp x19, x20, [sp], #112
    ret

.section .rodata,"a"
greeting:
    .incbin NOCTURNE_SPLASH
#ifdef NOCTURNE_ARM16
#if defined(NOCTURNE_M4_VIRT)
    .ascii "Nocturne  AArch64 EL1  m1n1 fixture\n"
#elif defined(NOCTURNE_M4)
    .ascii "Nocturne  AArch64 EL1  Apple AIC\n"
#else
    .ascii "Nocturne  AArch64 EL1  GICv3\n"
#endif
    .asciz "Translation  TG0=16KiB  TTBR0=48bit\n"
tile_ready:  .asciz "SME2  nested ZA and ZT0 restored  SVL="
svl128: .asciz "128\n"
svl256: .asciz "256\n"
svl512: .asciz "512\n"
tile_absent: .asciz "SME2  unavailable\n"
#else
    .asciz "Nocturne  AArch64 EL1  GICv3\n"
#endif
#if defined(NOCTURNE_SPRR) && defined(NOCTURNE_M4_VIRT)
active: .asciz "Isolation  SPRR fixture\n"
#elif defined(NOCTURNE_SPRR)
active: .asciz "Isolation  Apple SPRR\n"
#else
active: .asciz "Isolation  POR_EL0\n"
#endif
passed: .asciz "Nucleus  donation retired\n"


#ifndef CAPSULE_TEXT
#define CAPSULE_TEXT 0
#endif
.text
.globl capsule_text
capsule_text:
    ldr x0, =CAPSULE_TEXT
    ret

.text
.globl reflection_entry
reflection_entry:
#ifdef NOCTURNE_REFLECT
    ldr x0, =NOCTURNE_REFLECT
#else
    mov x0, #0
#endif
    ret

.globl worker_text
worker_text:
#ifdef WORKER_TEXT
    ldr x0, =WORKER_TEXT
#else
    mov x0, #0
#endif
    ret

// Slots 0 and 1 use ASIDs 1 and 2. The supervisor mappings are identical.
.globl select_space
select_space:
#ifdef WORKER_TEXT
    cmp x0, #2
    b.hs stop_bad_mapping
#ifdef NOCTURNE_M4
    ldr x1, =m4_tables_pa
    ldr x1, [x1]
#else
    ldr x1, =tables
#endif
#ifdef NOCTURNE_ARM16
    add x1, x1, x0, lsl #17
#else
    add x1, x1, x0, lsl #15
#endif
    add x0, x0, #1
    orr x1, x1, x0, lsl #48
    dsb ishst
    msr ttbr0_el1, x1
    isb
    mrs x0, ttbr0_el1
    cmp x0, x1
    b.ne stop_bad_mapping
    ret
#else
    b stop_bad_mapping
#endif

// Four kernel-only snapshots of the peer's Q0..Q31, FPCR, FPSR and
// TPIDR_EL0. Inherit the parent's image on a copy, changing just the
// thread pointer if a nonzero (pointer + 1) is supplied.
.globl peer_context
peer_context:
#ifdef NOCTURNE_REFLECT
    ldr x1, =peer_vectors
    ldr x2, =user_vectors + 1024
    ldr x3, =thread_pointers + 8
    mov x4, #544
    ubfx x5, x0, #2, #2
    madd x5, x5, x4, x1
    mov x6, x2
    mov x7, #33
1:  ldp x8, x9, [x6], #16
    stp x8, x9, [x5], #16
    subs x7, x7, #1
    b.ne 1b
    ldr x8, [x3]
    str x8, [x5]
    tbz x0, #4, 2f
    lsr x8, x0, #8
    cbz x8, 4f
    sub x8, x8, #1
    str x8, [x3]
    ret
2:  and x5, x0, #3
    madd x5, x5, x4, x1
    mov x7, #33
3:  ldp x8, x9, [x5], #16
    stp x8, x9, [x2], #16
    subs x7, x7, #1
    b.ne 3b
    ldr x8, [x5]
    str x8, [x3]
4:  ret
.pushsection .bss,"aw",%nobits
.balign 16
peer_vectors: .space 4*544
.popsection
#else
    b stop_bad_mapping
#endif

#ifdef NOCTURNE_ARM16
#include "tile.S"
#else
#include "../tile-off.h"
#endif
