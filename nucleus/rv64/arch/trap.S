// LP64D calling convention. The supervisor and the initial task use
// integer registers only. No general-purpose register leaks across sret.
.option nopic
.option norelax
.text
.globl enter_user
enter_user:
    li t0, 36
    bne a1, t0, fatal
    addi sp, sp, -144
    sd ra, 0(sp)
    sd gp, 8(sp)
    sd tp, 16(sp)
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11
    sd s\n, (24 + \n * 8)(sp)
    .endr
    sd a0, 120(sp)
    mv t6, a0
    ld t0, 256(t6)
    csrw sepc, t0
    // Only SPIE is initialized. In particular, clear SPP, SUM, MXR, FS
    // and VS. Never restore status bits supplied by a user register.
    li t0, 32
    csrw sstatus, t0
    csrw sscratch, sp
    .irp n,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    ld x\n, (\n * 8)(t6)
    .endr
    sret

.balign 4
.globl trap_entry
trap_entry:
    csrrw sp, sscratch, sp
    beqz sp, fatal
    sd t6, 128(sp)
    ld t6, 120(sp)
    .irp n,1,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30
    sd x\n, (\n * 8)(t6)
    .endr
    csrrw t0, sscratch, zero
    sd t0, 16(t6)
    ld t0, 128(sp)
    sd t0, 248(t6)
    csrr t0, sepc
    sd t0, 256(t6)
    csrr t0, sstatus
    sd t0, 264(t6)
    csrr t0, stval
    sd t0, 280(t6)
    csrr t0, scause
    sd t0, 272(t6)
    bgez t0, 1f
    call rearm_timer
1:  ld ra, 0(sp)
    ld gp, 8(sp)
    ld tp, 16(sp)
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11
    ld s\n, (24 + \n * 8)(sp)
    .endr
    addi sp, sp, 144
    li a0, 0
    ret

.globl rearm_timer
rearm_timer:
    rdtime t0
    li t1, 100000
    add t0, t0, t1
    csrw 0x14d, t0  // stimecmp on the 10 MHz virt timebase
    ret

// Nonblocking reads return UINT64_MAX when there is no byte. Do not
// leave the supervisor spinning with a user-specified blocking read.
.globl console
console:
    li t0, 0x10000000
    li t1, 1
    beq a0, t1, .Lput
    lbu t1, 5(t0)
    andi t1, t1, 1
    li a0, -1
    beqz t1, 1f
    lbu a0, 0(t0)
1:  ret
.Lput:
    lbu t1, 5(t0)
    andi t1, t1, 32
    beqz t1, .Lput
    sb a1, 0(t0)
    fence io, io
    li a0, 0
    ret

.globl puts
puts:
    mv t2, ra
    mv t3, a0
1:  lbu a1, 0(t3)
    beqz a1, 2f
    li a0, 1
    call console
    addi t3, t3, 1
    j 1b
2:  jr t2

.balign 4
.globl fatal
fatal:
    li a0, 127
.globl fail
fail:
    li t0, 0x10000000
    li t1, '!'
    sb t1, 0(t0)
    fence io, io
    li t0, 0x100000
#ifdef NOCTURNE_LOW
    csrr t1, satp
    beqz t1, 1f
    li t0, 0x10004000
1:
#endif
    li t1, 0x3333
    slli a0, a0, 16
    or t1, t1, a0
    sw t1, 0(t0)
1:  wfi
    j 1b
