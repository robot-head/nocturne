// LP64D calling convention. Only the reflected address space can use
// the F/D state. The supervisor and the initial task run with FS off.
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
    // Clear SPP, SUM, MXR, FS and VS. Never restore status bits from U.
    li t0, 32
    csrw sstatus, t0
#ifdef NOCTURNE_REFLECT
    csrr t0, satp
    srli t0, t0, 44
    andi t0, t0, 3
    li t1, 2
    bne t0, t1, .Linteger
    li t0, 0x6000
    csrs sstatus, t0
    lla t0, peer_fp
    ld t1, 0(t0)
    add t0, t0, t1
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    fld f\n, (8 + \n * 8)(t0)
    .endr
    ld t1, 264(t0)
    fscsr t1
.Linteger:
#endif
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
#ifdef NOCTURNE_REFLECT
    li t1, 0x6000
    and t0, t0, t1
    beqz t0, .Lsaved
    lla t0, peer_fp
    ld t2, 0(t0)
    add t0, t0, t2
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    fsd f\n, (8 + \n * 8)(t0)
    .endr
    frcsr t2
    sd t2, 264(t0)
    fscsr zero
    csrc sstatus, t1
.Lsaved:
#endif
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

// Hart zero owns the four FP images. The dispatcher selects a live
// bank or requests inheritance from the interrupted thread. No guest
// address or register can select the kernel storage for the images.
.globl peer_context
peer_context:
#ifdef NOCTURNE_REFLECT
    lla t0, peer_fp
    ld t1, 0(t0)
    srli t2, a0, 2
    andi t2, t2, 3
    slli t2, t2, 9
    bne t1, t2, fatal
    andi t2, a0, 3
    slli t2, t2, 9
    beq t1, t2, fatal
    sd t2, 0(t0)
    andi t3, a0, 16
    beqz t3, 2f
    add t1, t0, t1
    add t2, t0, t2
    li t3, 33
1:  ld t4, 8(t1)
    sd t4, 8(t2)
    addi t1, t1, 8
    addi t2, t2, 8
    addi t3, t3, -1
    bnez t3, 1b
2:  ret
.pushsection .bss,"aw",@nobits
.balign 64
peer_fp: .space 8 + 4 * 512
.popsection
#else
    j fatal
#endif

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
