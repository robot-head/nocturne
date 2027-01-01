// Unprivileged acceptance task. All output and control flow go through
// the same public ECALL ABI used by an interactive init.
.option nopic
.option norelax
.section .user,"ax"
.globl init
init:
    li s1, 0x480000
    li t0, 0x500000
    bne sp, t0, .Lbad
    li s2, 0x734678ab
    sd s2, -8(sp)

    li a7, 65538             // cannot truncate to VSpaceMap
    ecall
    li t0, 38
    bne a0, t0, .Lbad
    li a7, 1
    li a0, 77                // wrong root
    li a1, 3
    ecall
    li t0, 13
    bne a0, t0, .Lbad
    li a0, 0
    ecall
    mv s0, a0
    li t0, 129               // epoch 2, slot 1
    bne s0, t0, .Lbad
    li a7, 2
    addi a0, s0, 64          // wrong generation
    mv a1, s1
    li a2, 3
    ecall
    li t0, 13
    bne a0, t0, .Lbad
    mv a0, s0
    li a2, 7                 // no W+X
    ecall
    li t0, 22
    bne a0, t0, .Lbad
    lla a1, caps_ok
    call .Lputs

    call .Lmap
    ld t0, 0(s1)
    bnez t0, .Lbad
    mv a0, s0
    li a1, 0
    li a2, 1                 // never grant sector 1
    li a7, 3
    ecall
    li t0, 13
    bne a0, t0, .Lbad
    mv a0, s0
    li a2, 0
    ecall
#ifdef NVME_DENY
    li t0, 13
    bne a0, t0, .Lbad
    ld t0, 0(s1)
    bnez t0, .Lbad
    ld t0, 504(s1)
    bnez t0, .Lbad
    lla a1, disk_ok
    call .Lputs
#elif defined(DISK_TEST)
    bnez a0, .Lbad
    li t0, 0x1122334455667788
    ld t1, 0(s1)
    bne t0, t1, .Lbad
    ld t1, 504(s1)
    bne t0, t1, .Lbad
    sd s2, 0(s1)
    not t1, s2
    sd t1, 504(s1)
    mv a0, s0
    li a1, 1
    li a2, 0
    li a7, 3
    ecall
    bnez a0, .Lbad
    lla a1, disk_ok
    call .Lputs
#else
    li t0, 13
    bne a0, t0, .Lbad
#endif
    sd s2, 0(s1)
    ld t0, 0(s1)
    bne t0, s2, .Lbad
    li a7, 2
    mv a0, s0
    mv a1, s1
    li a2, 0
    ecall
    bnez a0, .Lbad
    li a7, 4
    li a0, 4
    lla a1, .Lretired
    ecall
    bnez a0, .Lbad
    ld t0, 0(s1)             // stale TLB entry would bypass the upcall
    j .Lbad
.Lretired:
    li t0, 13
    bne a0, t0, .Lbad
    bne a1, s1, .Lbad
    li a0, 4
    lla a1, .Lprotected
    ecall
    bnez a0, .Lbad
    li t0, 0x80000000
    sd s2, 0(t0)             // supervisor text must be inaccessible
    j .Lbad
.Lprotected:
    li t0, 15
    bne a0, t0, .Lbad
    li t0, 0x80000000
    bne a1, t0, .Lbad
    li a0, 4
    lla a1, .Ldenied
    ecall
    bnez a0, .Lbad
    li t0, 0x481000
.Lforeign:
    ld t1, 0(t0)
    j .Lbad
.Ldenied:
    li t0, 13
    bne a0, t0, .Lbad
    li t0, 0x481000
    bne a1, t0, .Lbad
    lla t0, .Lforeign
    bne a2, t0, .Lbad
    lla a1, fault_ok
    call .Lputs
    call .Lmap
    ld t0, 0(s1)             // same capability retains the same page
    bne t0, s2, .Lbad

    li a7, 4
1:  li a0, 0
    ecall
    beqz a0, 1b
    ld t0, -8(sp)
    bne s2, t0, .Lbad
    lla a1, timer_ok
    call .Lputs
    li a1, 0                 // exit while mapped exercises teardown
    j .Lexit
.Lbad:
    li a1, 41
.Lexit:
    li a7, 4
    li a0, 3
    ecall
    j .Lbad
.Lmap:
    li a7, 2
    mv a0, s0
    mv a1, s1
    li a2, 3
    ecall
    bnez a0, .Lbad
    ret
.Lputs:
    mv t2, a1
1:  lbu a1, 0(t2)
    beqz a1, 2f
    li a0, 1
    li a7, 4
    ecall
    bnez a0, .Lbad
    addi t2, t2, 1
    j 1b
2:  ret
#ifdef NVME_DENY
disk_ok: .asciz "Init  unsupported NVMe namespace declined\n"
#elif defined(NVME_TEST)
disk_ok: .asciz "Init  NVMe sector read and write passed\n"
#elif defined(DISK_TEST)
disk_ok: .asciz "Init  VirtIO sector read and write passed\n"
#endif
caps_ok:  .asciz "Init  capability checks passed\n"
fault_ok: .asciz "Init  unmap and protection faults delivered\n"
timer_ok: .asciz "Init  timer and register round trip passed\n"
