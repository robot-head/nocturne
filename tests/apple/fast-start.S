// QEMU virt, EL1h. Two 64 KiB stacks, one identity mapping.
.section .boot,"ax"
.global _start
_start:
    msr daifset, #15
    ldr x0, =top
    mov sp, x0
    mov x0, #0
    b setup

.global second
second:
    msr daifset, #15
    ldr x0, =top
    sub sp, x0, #65536
    mov x0, #1
setup:
    mov x1, #(1 << 20)
    msr cpacr_el1, x1
    adr x1, vectors
    msr vbar_el1, x1
    isb
    bl exercise_fast
    b nocturne_bad_fiq

.balign 2048
vectors:
    .rept 6
    b nocturne_bad_fiq
    .space 124
    .endr
    b nocturne_fiq
    .space 124
    .rept 9
    b nocturne_bad_fiq
    .space 124
    .endr

.global cpu_on
cpu_on:
    ldr x0, =0xc4000003
    mov x1, #1
    adr x2, second
    mov x3, #0
    hvc #0
    ret

// Use Group 0 SGI 1 to deliver the same FIQ as the Apple IPI.
.global nocturne_notify
nocturne_notify:
    cmp x0, #1
    b.ne nocturne_bad_fiq
    cmp x1, #1
    b.ne nocturne_bad_fiq
    ldr x0, =0x01000002
    msr ICC_SGI0R_EL1, x0
    isb
    ret

.global nocturne_claim
nocturne_claim:
    mrs x0, ICC_IAR0_EL1
    cmp x0, #1
    b.eq 1f
    cmp x0, #30
    b.ne nocturne_bad_fiq
1:  isb
    ret

.global nocturne_finish
nocturne_finish:
    dsb sy
    msr ICC_EOIR0_EL1, x0
    isb
    ret

.global nocturne_bad_fiq
nocturne_bad_fiq:
    mov x0, #0x09000000
    mov w1, #'!'
    str w1, [x0]
.global power_off
power_off:
    ldr x0, =0x84000008
    hvc #0
1:  wfi
    b 1b
