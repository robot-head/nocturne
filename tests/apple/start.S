.section .boot,"ax"
.global _start
_start:
    msr daifset, #15
    mov x0, #(1 << 20)
    msr cpacr_el1, x0
    isb
    ldr x0, =top
    mov sp, x0
    bl exercise
    // If stage 1 returns, print a single failure marker.
    mov x0, #0x09000000
    mov w1, #'?'
    str w1, [x0]
    ldr x0, =0x84000008
    hvc #0
1:  wfi
    b 1b
