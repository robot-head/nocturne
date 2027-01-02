// Single-hart QEMU virt. M-mode provisions HS and a bounded PMP domain.
// The VS guest has Sv48x4 G-stage access only to its RAM and one UART.
.option arch,+h
.option nopic
.option norelax
.equ RAM, 0x82000000
.equ ROOT, 0x80100000
.equ L2, ROOT + 0x4000
.equ L1, ROOT + 0x5000
.equ DEV, ROOT + 0x6000
.equ UART, ROOT + 0x7000
.equ BLOCKS, GUEST_MIB / 32
.equ SBI_BASE, 0x10
.equ SBI_TIME, 0x54494d45
.equ SBI_SRST, 0x53525354
.section .boot,"ax"
.balign 4
.globl _start
_start:
    csrw mie, zero
    csrw satp, zero
    lla t0, fail
    csrw mtvec, t0
    csrw stvec, t0
    csrr t0, misa
    andi t0, t0, 128
    beqz t0, unsupported
    // TOR ranges: finisher, UART, private monitor and guest memory.
    li t0, 0x100000 >> 2
    csrw pmpaddr0, t0
    addi t0, t0, 1024
    csrw pmpaddr1, t0
    li t0, 0x10000000 >> 2
    csrw pmpaddr2, t0
    addi t0, t0, 1024
    csrw pmpaddr3, t0
    li t0, 0x80000000 >> 2
    csrw pmpaddr4, t0
    li t0, (RAM + (GUEST_MIB << 20)) >> 2
    csrw pmpaddr5, t0
    li t0, 0x0f000b000b00
    csrw pmpcfg0, t0
    csrr t1, pmpcfg0
    bne t0, t1, unsupported
    li t0, 0xf0b5ff               // include VS ECALL and guest page faults
    csrw medeleg, t0
    li t0, 0x666
    csrw mideleg, t0
    li t0, 7
    csrw mcounteren, t0
    li t0, 1 << 63                // Sstc
    csrs menvcfg, t0
    csrr t0, menvcfg
    bgez t0, unsupported
    li t0, (1 << 11) | (3 << 13)
    csrw mstatus, t0
    lla t0, supervisor
    csrw mepc, t0
    mret

supervisor:
    li sp, 0x81000000
    lla t0, bss_begin
    lla t1, bss_end
1:  bgeu t0, t1, 2f
    sd zero, 0(t0)
    addi t0, t0, 8
    j 1b
2:  li t0, ROOT
    li t1, ROOT + 0x8000
1:  sd zero, 0(t0)
    addi t0, t0, 8
    bltu t0, t1, 1b
    li t0, ROOT
    li t1, (L2 >> 2) | 1
    sd t1, 0(t0)
    li t0, L2
    li t1, (L1 >> 2) | 1
    sd t1, 16(t0)
    li t1, (DEV >> 2) | 1
    sd t1, 0(t0)
    li t0, DEV
    li t1, (UART >> 2) | 1
    sd t1, 1024(t0)
    li t0, UART
    li t1, (0x10000000 >> 2) | 0xd7  // 4 KiB, V R W U A D
    sd t1, 0(t0)
    li t0, (9 << 60) | (1 << 44) | (ROOT >> 12)
    csrw hgatp, t0
    csrr t1, hgatp
    bne t0, t1, unsupported
    hfence.gvma
    lla a0, banner
    call puts
    li a0, 1
    li a1, GUEST_MIB
    call vesper_hv_boot
    csrw hgatp, zero
    beqz a0, retired
    li t0, 1
    bne a0, t0, fail
    lla a0, fault
    j shutdown
retired:
    lla a0, done
    j shutdown

// Each software extent expands to sixteen 2 MiB leaves. There is no
// mapping of the monitor or its page tables in the G-stage root.
.globl guest_install
guest_install:
    li t0, BLOCKS
    bgeu a0, t0, fail
    li t0, RAM
    slli t1, a0, 25
    add t0, t0, t1
    bne a1, t0, fail
    srli a1, a1, 2
    ori a1, a1, 0xdf             // V R W X U A D
    li a2, 1 << 19
    j span
.globl guest_remove
guest_remove:
    li t0, BLOCKS
    bgeu a0, t0, fail
    li a1, 0
    li a2, 0
span:
    li t0, L1 + 16 * 8
    slli t1, a0, 7
    add t0, t0, t1
    li t1, 16
1:  sd a1, 0(t0)
    addi t0, t0, 8
    add a1, a1, a2
    addi t1, t1, -1
    bnez t1, 1b
    ret

.globl guest_fence
guest_fence:
    li t0, 1
    bne a1, t0, fail
    fence rw, rw
    hfence.gvma zero, a1
    ret

.globl guest_enter
guest_enter:
    // Save HS callee-saved state in monitor memory. Never use a guest
    // stack for trap handling. Leave two temporary words at the bottom.
    addi sp, sp, -240
    sd ra, 16(sp)
    sd gp, 24(sp)
    sd tp, 32(sp)
    frcsr t0
    sd t0, 40(sp)
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11
    sd s\n, 48+8*\n(sp)
    fsd fs\n, 144+8*\n(sp)
    .endr
    csrw sscratch, sp
    fence rw, rw
    hfence.gvma
    li t0, 0xb1ff
    csrw hedeleg, t0
    li t0, 0x444
    csrw hideleg, t0
    li t0, 7
    csrw hcounteren, t0
    // VU clock_gettime uses rdtime in the Linux vDSO. HCOUNTEREN
    // alone admits VS, while user reads also require SCOUNTEREN.TM.
    li t0, 2
    csrw scounteren, t0
    li t0, 1 << 63
    csrs henvcfg, t0
    csrw htimedelta, zero
    li t0, -1
    csrw vstimecmp, t0
    li t0, (2 << 32) | (1 << 7) | (1 << 8)
    csrw hstatus, t0
    csrw vsatp, zero
    csrw vsstatus, zero
    lla t0, trap
    csrw stvec, t0
    li t0, GUEST_ENTRY
    csrw sepc, t0
    li t0, (1 << 8) | (3 << 13)
    csrw sstatus, t0
    fscsr zero
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    fmv.d.x f\n, zero
    .endr
    .irp n,1,2,3,4,5,6,7,8,9,10,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    li x\n, 0
    .endr
    li a1, RAM + ((GUEST_MIB - 2) << 20)
    sret

// Minimal SBI v1.0. The VS timer is delivered directly via Sstc.
// All calls except shutdown preserve registers other than a0 and a1.
.balign 4
trap:
    csrrw sp, sscratch, sp
    sd t0, 0(sp)
    sd t1, 8(sp)
    csrr t0, scause
    li t1, 10
    bne t0, t1, guest_fault
    li t0, SBI_BASE
    beq a7, t0, base
    bnez a6, invalid
    li t0, SBI_TIME
    beq a7, t0, timer
    li t0, SBI_SRST
    beq a7, t0, reset
invalid:
    li a0, -2
    li a1, 0
    j resume
timer:
    csrw vstimecmp, a0
    li a1, 0
    j success
base:
    li t0, 6
    bgtu a6, t0, invalid
    li a1, 0x1000000
    beqz a6, success
    li t0, 3
    beq a6, t0, probe
    li a1, 0
    j success
probe:
    li a1, 1
    li t0, SBI_BASE
    beq a0, t0, success
    li t0, SBI_TIME
    beq a0, t0, success
    li t0, SBI_SRST
    beq a0, t0, success
    li a1, 0
success:
    li a0, 0
resume:
    csrr t0, sepc
    addi t0, t0, 4
    csrw sepc, t0
    ld t0, 0(sp)
    ld t1, 8(sp)
    csrrw sp, sscratch, sp
    sret
reset:
    or a0, a0, a1
    beqz a0, leave
guest_fault:
    li a0, 1
leave:
    csrw scounteren, zero
    lla t0, fail
    csrw stvec, t0
    li t0, -1
    csrw vstimecmp, t0
    li t0, L2
    sd zero, 0(t0)
    ld ra, 16(sp)
    ld gp, 24(sp)
    ld tp, 32(sp)
    ld t0, 40(sp)
    fscsr t0
    .irp n,0,1,2,3,4,5,6,7,8,9,10,11
    ld s\n, 48+8*\n(sp)
    fld fs\n, 144+8*\n(sp)
    .endr
    addi sp, sp, 240
    ret

.balign 4
fail:
    lla a0, broken
    j shutdown
unsupported:
    lla a0, missing
shutdown:
    call puts
    li a0, 0x100000
    li a1, 0x5555
    sw a1, 0(a0)
1:  wfi
    j 1b
puts:
    li a1, 0x10000000
1:  lbu a2, 0(a0)
    beqz a2, 2f
    sb a2, 0(a1)
    addi a0, a0, 1
    j 1b
2:  ret

banner:  .asciz "Nocturne HS Sv48x4\n"
done:    .asciz "\nNocturne stage2 retired\n"
fault:   .asciz "\nNocturne stage2 guest fault\n"
broken:  .asciz "\nNocturne stage2 monitor fault\n"
missing: .asciz "\nNocturne stage2 unsupported\n"
