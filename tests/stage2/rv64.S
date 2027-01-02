// Minimal RV64 Image. The runner writes the test address at offset 64.
.option norelax
.option norvc
.text
.globl _start
_start:
    j start
    nop
    .quad 0x200000, 4096, 0
    .long 2
    .space 12
    .ascii "RISCV\0\0\0RSC\x05"
    .long 0
address: .quad 0
start:
    bnez a0, bad
    lwu t1, 0(a1)
    li t2, 0xedfe0dd0
    bne t1, t2, bad
    li a7, 0x10
    li a6, 0
    ecall
    bnez a0, bad
    li t0, 0x1000000
    bne a1, t0, bad
    li t0, 0x10000000
    li t1, 'P'
    sb t1, 0(t0)
    lla t1, address
    ld t1, 0(t1)
    lbu t2, 0(t1)
    li t1, 'K'
    sb t1, 0(t0)
    li a0, 0
    j power
bad:
    li a0, 1
power:
    li a7, 0x53525354
    li a6, 0
    li a1, 0
    ecall
    j bad
