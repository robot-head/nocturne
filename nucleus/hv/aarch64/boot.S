// QEMU virt. The first 32 MiB belong exclusively to EL2. No DMA
// devices, secondary PEs, host filesystem or monitor in this profile.
.equ RAM, 0x42000000
.equ ROOT, 0x40100000
.equ DEV, 0x40104000
.equ BLOCKS, GUEST_MIB / 32
.section .boot,"ax"
.globl _start
_start:
    b start
    nop
    .quad 0x80000
    .quad 0x1f80000
    .quad 0xa
    .space 24
    .long 0x644d5241
    .long 0
start:
    msr daifset, #15
    mrs x0, CurrentEL
    cmp x0, #8
    b.ne unsupported
    msr spsel, #1
    mov x0, #0x41000000
    mov sp, x0
    adr x0, vectors
    msr vbar_el2, x0
    isb
    mrs x0, id_aa64mmfr1_el1
    ubfx x1, x0, #8, #4          // VH
    cmp x1, #1
    b.ne unsupported
    mrs x0, id_aa64mmfr0_el1
    ubfx x1, x0, #32, #4         // TGran16_2
    cbnz x1, 1f
    ubfx x1, x0, #20, #4         // inherit TGran16
    add x1, x1, #1
1:  sub x1, x1, #2
    cmp x1, #1
    b.hi unsupported
    and x1, x0, #15              // PARange >= 40 bits
    cmp x1, #2
    b.lo unsupported
    ldr x0, =bss_begin
    ldr x1, =bss_end
1:  cmp x0, x1
    b.hs 2f
    stp xzr, xzr, [x0], #16
    b 1b
2:  ldr x0, =ROOT
    mov x1, #2048
1:  stp xzr, xzr, [x0], #16
    subs x1, x1, #1
    b.ne 1b
    mov x0, #0x33ff
    msr cptr_el2, x0
    isb
    adr x0, banner
    bl puts
    mov x0, #2
    mov x1, #GUEST_MIB
    bl vesper_hv_boot
    cbz x0, retired
    cmp x0, #1
    b.ne fail
    adr x0, fault
    b shutdown
retired:
    adr x0, done
    b shutdown

// Defense in depth at the .vsys boundary. Only exact identity blocks
// in the boot donation may be installed, in increasing order.
.globl guest_install
guest_install:
    cmp x0, #BLOCKS
    b.hs fail
    mov x2, #RAM
    add x2, x2, x0, lsl #25
    cmp x2, x1
    b.ne fail
    ldr x2, =(ROOT + 33 * 8)
    ldr x3, [x2, x0, lsl #3]
    cbnz x3, fail
    mov x3, #0x7fd              // L2, AF, inner shareable, RW, normal WB
    orr x1, x1, x3
    str x1, [x2, x0, lsl #3]
    ret

.globl guest_remove
guest_remove:
    cmp x0, #BLOCKS
    b.hs fail
    ldr x2, =(ROOT + 33 * 8)
    str xzr, [x2, x0, lsl #3]
    ret

.globl guest_fence
guest_fence:
    cmp x1, #1
    b.ne fail
    dsb ishst
    tlbi vmalls12e1is
    dsb ish
    isb
    ret

.globl guest_enter
guest_enter:
    // Explicitly donate just GICD, the CPU0 redistributor and PL011.
    // A 16 KiB device page is the smallest grant at this granule.
    ldr x0, =ROOT
    ldr x1, =(DEV + 3)
    str x1, [x0, #32]
    ldr x0, =DEV
    ldr x1, =0x400000080007c3   // L3 Device, AF, RW, XN
    mov x2, #0
1:  cmp x2, #4
    b.lo 2f
    cmp x2, #40
    b.lo 3f
2:  orr x3, x1, x2, lsl #14
    str x3, [x0, x2, lsl #3]
3:  add x2, x2, #1
    cmp x2, #48
    b.lo 1b
    mov x2, #1024
    orr x3, x1, x2, lsl #14
    str x3, [x0, x2, lsl #3]
    dsb sy
    ldr x0, =0x8002b560          // IPA 32, PA 40, L2 start, TG0 16K
    msr vtcr_el2, x0
    ldr x0, =(ROOT + (1 << 48))
    msr vttbr_el2, x0
    isb
    tlbi vmalls12e1is
    dsb ish
    isb
    mrs x0, icc_sre_el2
    orr x0, x0, #15
    msr icc_sre_el2, x0
    isb
    mrs x0, id_aa64mmfr1_el1
    ubfx x0, x0, #40, #4
    cbz x0, 1f
    mov x0, #0xc00               // MCE2, MSCEn for guest MOPS
    msr S3_4_C1_C2_2, x0         // HCRX_EL2
1:  mov x0, #0xc00
    msr cnthctl_el2, x0
    msr cntvoff_el2, xzr
    msr mdcr_el2, xzr
    mrs x0, midr_el1
    msr vpidr_el2, x0
    mrs x0, mpidr_el1
    msr vmpidr_el2, x0
    ldr x0, =0x30d00800
    msr sctlr_el1, x0
    ldr x0, =0x30480080001       // API, APK, E2H, RW, TSC, VM
    msr hcr_el2, x0
    isb
    mov x0, #0x300000            // VHE FPEN
    msr cptr_el2, x0
    isb
    stp x18, x19, [sp, #-16]!
    stp x20, x21, [sp, #-16]!
    stp x22, x23, [sp, #-16]!
    stp x24, x25, [sp, #-16]!
    stp x26, x27, [sp, #-16]!
    stp x28, x29, [sp, #-16]!
    stp q8, q9, [sp, #-32]!
    stp q10, q11, [sp, #-32]!
    stp q12, q13, [sp, #-32]!
    stp q14, q15, [sp, #-32]!
    mrs x0, fpcr
    mrs x1, fpsr
    stp x0, x1, [sp, #-16]!
    stp x30, xzr, [sp, #-16]!
    mov x0, #0x3c5               // EL1h, interrupts masked
    msr spsr_el2, x0
    ldr x0, =GUEST_ENTRY
    msr elr_el2, x0
    ldr x0, =(RAM + ((GUEST_MIB - 2) << 20))
    .irp n,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30
    mov x\n, xzr
    .endr
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    movi v\n\().16b, #0
    .endr
    eret
.ltorg

.balign 2048
vectors:
    .rept 8
    b fail
    .balign 128
    .endr
    b sync
    .balign 128
    .rept 7
    b stop_fault
    .balign 128
    .endr
sync:
    mrs x1, esr_el2
    lsr x1, x1, #26
    cmp x1, #0x16
    b.ne stop_fault
    ldr w1, =0x84000000
    sub w2, w0, w1
    cbz w2, version
    cmp w2, #8
    b.eq power_off
    cmp w2, #9
    b.eq stop_fault
    mov x0, #-1
    eret
version:
    mov x0, #2                  // PSCI 0.2
    eret
power_off:
    mov x0, #0
    b leave
stop_fault:
    mov x0, #1
leave:
    // Keep the VMID selected until every removal is acknowledged.
    ldr x1, =ROOT
    str xzr, [x1, #32]
    mrs x1, hcr_el2
    bic x1, x1, #1
    msr hcr_el2, x1
    isb
    ldp x30, xzr, [sp], #16
    ldp x1, x2, [sp], #16
    msr fpcr, x1
    msr fpsr, x2
    ldp q14, q15, [sp], #32
    ldp q12, q13, [sp], #32
    ldp q10, q11, [sp], #32
    ldp q8, q9, [sp], #32
    ldp x28, x29, [sp], #16
    ldp x26, x27, [sp], #16
    ldp x24, x25, [sp], #16
    ldp x22, x23, [sp], #16
    ldp x20, x21, [sp], #16
    ldp x18, x19, [sp], #16
    ret

fail:
    adr x0, broken
    b shutdown
unsupported:
    adr x0, missing
shutdown:
    bl puts
    ldr w0, =0x84000008
    smc #0
1:  wfi
    b 1b
puts:
    mov x1, #0x09000000
1:  ldrb w2, [x0], #1
    cbz w2, 2f
    str w2, [x1]
    b 1b
2:  ret

banner:  .asciz "Nocturne EL2 VHE 16K\n"
done:    .asciz "\nNocturne stage2 retired\n"
fault:   .asciz "\nNocturne stage2 guest fault\n"
broken:  .asciz "\nNocturne stage2 monitor fault\n"
missing: .asciz "\nNocturne stage2 unsupported\n"
