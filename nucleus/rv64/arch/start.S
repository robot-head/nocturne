// QEMU virt reset, RV64GC with Sstc. No OpenSBI or firmware calls.
.option nopic
.option norelax
.section .boot,"ax"
.balign 4
.globl _start
_start:
    csrr a0, mhartid
    li t0, HARTS
    bgeu a0, t0, .Lpark
    csrw mie, zero
    csrw satp, zero
    lla t0, fatal
    csrw mtvec, t0
    csrw stvec, t0
    csrw sscratch, zero
    // Higher priority TOR entries deny both the donation and an adjacent
    // domain, even when a translation exists. Only the primary hart may
    // loan the donation. Bounds are constant for the lifetime of the hart.
    bnez a0, 1f
    // Clear the private tail of each 2 MiB task slot, including the
    // window and stack. No part of either admitted image is changed.
    lla t0, user_clear
    lla t1, user_limit
    call .Lclear
#ifdef WORKER_TEXT
    lla t0, worker_clear
    lla t1, worker_limit
    call .Lclear
#endif
1:
    lla t0, window_frame
    srli t0, t0, 2
    csrw pmpaddr0, t0
    addi t0, t0, 1024
    csrw pmpaddr1, t0
    addi t0, t0, 1024
    csrw pmpaddr2, t0
    // Lower-priority NAPOT entries for RAM, UART and the test finisher.
    li t0, (0x80000000 >> 2) | (0x400000 / 8 - 1)
    csrw pmpaddr3, t0
#if defined(DISK_TEST) && !defined(NVME_TEST)
    li t0, (0x10000000 >> 2) | (8192 / 8 - 1)
#else
    li t0, (0x10000000 >> 2) | (4096 / 8 - 1)
#endif
    csrw pmpaddr4, t0
    li t0, (0x100000 >> 2) | (4096 / 8 - 1)
    csrw pmpaddr5, t0
#ifdef NVME_TEST
    // PCI 00:01.0 configuration page and the two BAR0 pages we use.
    // Neither range is user-mapped. No other PCI or VirtIO aperture.
    li t0, (0x30008000 >> 2) | (4096 / 8 - 1)
    csrw pmpaddr6, t0
    li t0, (0x40000000 >> 2) | (8192 / 8 - 1)
    csrw pmpaddr7, t0
    li t0, 0x1b1b1b1b1f080800
#elif defined(NOCTURNE_DISPLAY)
    // Keyboard profiles add the privileged inspection surface.
#ifdef NOCTURNE_KEYBOARD
    li t0, (0x81000000 >> 2) | (0x400000 / 8 - 1)
#else
    li t0, (0x81000000 >> 2) | (0x200000 / 8 - 1)
#endif
    csrw pmpaddr6, t0
    li t0, (0x10100000 >> 2) | (4096 / 8 - 1)
    csrw pmpaddr7, t0
    li t0, 0x1b1b1b1b1f080800
#else
    li t0, 0x1b1b1f080800
#endif
    csrw pmpcfg0, t0
    csrr t1, pmpcfg0
    bne t0, t1, fatal
#if defined(NOCTURNE_NIC) || defined(NOCTURNE_KEYBOARD) || defined(WORKER_TEXT)
    li t2, 0
#ifdef NOCTURNE_NIC
    // Reserve exactly the second VirtIO MMIO page. Do not widen the UART
    // or include the block-device page on network-only boots.
    li t0, (0x10002000 >> 2) | (4096 / 8 - 1)
    csrw pmpaddr8, t0
    li t2, 0x1b
#endif
#ifdef NOCTURNE_KEYBOARD
    // Entry 9 grants only virtio-mmio-bus.2 to the supervisor.
    li t0, (0x10003000 >> 2) | (4096 / 8 - 1)
    csrw pmpaddr9, t0
    li t0, 0x1b00
    or t2, t2, t0
#endif
#ifdef WORKER_TEXT
    // Entry 10 covers only the second task slot. The first 4 MiB
    // already contain the kernel and client, including the TOR exclusions.
    li t0, (0x80400000 >> 2) | (0x200000 / 8 - 1)
    csrw pmpaddr10, t0
    li t0, 0x1f0000
    or t2, t2, t0
#endif
    csrw pmpcfg2, t2
    csrr t1, pmpcfg2
    bne t2, t1, fatal
#endif
    lla t0, machine_call
    csrw mtvec, t0
    li t0, 0xb1ff
    csrw medeleg, t0
    li t0, 32
    csrw mideleg, t0
    li t0, 2
    csrw mcounteren, t0
    li t0, 1 << 63
    csrs menvcfg, t0
    csrr t0, menvcfg
    bgez t0, fatal
    li t0, 1 << 11
    csrw mstatus, t0
    lla t0, supervisor
    csrw mepc, t0
    mret
.Lpark:
    wfi
    j .Lpark

// This is the only M-mode service. The caller is a fixed supervisor
// ECALL site. A request cannot change the bounds, other PMP entries,
// execute bit, or lock bit. Trap handlers can clobber only ABI temporaries.
.balign 4
machine_call:
    csrr t0, mcause
    li t1, 9
    bne t0, t1, fatal
    csrr t0, mhartid
    bnez t0, fatal
    csrr t0, mepc
    lla t1, .Lexchange
    bne t0, t1, fatal
    addi t0, t0, 4
    csrw mepc, t0
    li t0, 8
    beq a0, t0, 1f
    li t0, 9
    beq a0, t0, 1f
    li t0, 11
    bne a0, t0, fatal
1:
    csrr t1, pmpcfg0
    li t2, ~0xff00
    and t0, t1, t2
    slli a0, a0, 8
    or t0, t0, a0
    csrw pmpcfg0, t0
    sfence.vma
    csrr t2, pmpcfg0
    bne t2, t0, fatal
    srli a0, t1, 8
    andi a0, a0, 255
    mret

.globl pmp_exchange
pmp_exchange:
.Lexchange:
    ecall
    ret

supervisor:
    bnez a0, .Lsecondary
    lla sp, stack_top
    lla t0, bss_begin
    lla t1, bss_end
    call .Lclear
    lla a0, tables
    lla a1, text_end
    lla a2, ro_end
    lla a3, stack_guard
    lla a4, stack_top
    call vesper_rv_prepare
    beqz a0, fatal
#ifdef NOCTURNE_DISPLAY
    mv s0, a0
    call enable_output
    beqz a0, fatal
    mv a0, s0
#endif
    fence rw, rw
    csrw satp, a0
    sfence.vma
    csrr t1, satp
    bne t1, a0, fatal
    lla t0, active_root
    fence rw, w
    sd a0, 0(t0)
    li t3, 1
    li t4, HARTS
.Ljoin:
    bgeu t3, t4, .Lready
    lla t0, mailboxes
    slli t1, t3, 6
    add t0, t0, t1
.Lwait:
    ld t1, 0(t0)
    beqz t1, .Lwait
    fence r, rw
    addi t3, t3, 1
    j .Ljoin
.Lready:
    lla a0, greeting
    call puts
    li a0, 1
    li a1, '0' + HARTS
    call console
    lla a0, line_end
    call puts
    lla t0, trap_entry
    csrw stvec, t0
    call rearm_timer
    li t0, 32
    csrs sie, t0
    lla a0, window_frame
    srli a0, a0, 12
    li a1, HARTS
    call vesper_rv_boot_entry
    bnez a0, fail
    lla a0, success
    call puts
    li t0, 0x100000
    li t1, 0x5555
    sw t1, 0(t0)
    j .Lpark
.Lclear:
    sd zero, 0(t0)
    addi t0, t0, 8
    bltu t0, t1, .Lclear
    ret

// Only hart 0 submits work. Each peer performs an acquire before reading
// its private mailbox and a release after the address-scoped fence.
.Lsecondary:
    lla t0, active_root
1:  ld t1, 0(t0)
    beqz t1, 1b
    fence r, rw
    csrw satp, t1
    sfence.vma
    lla t0, mailboxes
    slli t1, a0, 6
    add t0, t0, t1
    li t1, 1
    fence rw, w
    sd t1, 0(t0)
2:  ld t1, 24(t0)
    beqz t1, 2b
    fence r, rw
    ld t1, 8(t0)
    ld t2, 16(t0)
    sfence.vma t1, t2
    fence rw, w
    sd zero, 24(t0)
    j 2b

.globl board_flush
board_flush:
    beqz a0, .Llocal
    li t1, HARTS
    bgeu a0, t1, fatal
    lla t0, mailboxes
    slli t1, a0, 6
    add t0, t0, t1
    sd a1, 8(t0)
    sd a2, 16(t0)
    li t1, 1
    fence rw, w
    sd t1, 24(t0)
1:  ld t1, 24(t0)
    bnez t1, 1b
    fence r, rw
    ret
.Llocal:
    sfence.vma a1, a2
    ret

// The general installer is closed as soon as translation is enabled.
.globl install_pte
install_pte:
    csrr t0, satp
#ifdef NOCTURNE_REFLECT
    bnez t0, .Lpeer_leaf
#else
    bnez t0, fatal
#endif
    li t0, 13
    bgeu a0, t0, fatal
    li t0, 512
    bgeu a1, t0, fatal
    lla t0, tables
    slli a0, a0, 12
    add t0, t0, a0
    slli a1, a1, 3
    add t0, t0, a1
    ld t1, 0(t0)
    bnez t1, fatal
    sd a2, 0(t0)
    ret

#ifdef NOCTURNE_REFLECT
// A reflected one-hart image may replace private arena pages or
// drop W from an existing data leaf in a two-image layout.
.Lpeer_leaf:
    li t0, 11
    bne a0, t0, fatal
    li t0, 320
    bltu a1, t0, .Lpeer_seal
    addi t0, a1, -320
    li t1, 64
    bgeu t0, t1, fatal
    beqz a2, .Lpeer_write
    li t0, (0x80400000 >> 2)
    slli t1, a1, 10
    add t0, t0, t1
    ori t0, t0, 211
    ori t1, a2, 4
    ori t0, t0, 4
    bne t0, t1, fatal
.Lpeer_write:
    lla t0, tables
    li t1, 11 * 4096
    add t0, t0, t1
    slli a1, a1, 3
    add t0, t0, a1
    sd a2, 0(t0)
    fence rw, rw
    ret
.Lpeer_seal:
    li t0, WORKER_TEXT
    srli t0, t0, 62
    li t1, 1
    bne t0, t1, fatal
    // Require the same private PFN, V|R|U|A|D and no execute bit.
    li t0, (0x80400000 >> 2)
    slli t1, a1, 10
    add t0, t0, t1
    ori t0, t0, 211
    bne t0, a2, fatal
    lla t0, tables
    li t1, 11 * 4096
    add t0, t0, t1
    slli a1, a1, 3
    add t0, t0, a1
    ld t1, 0(t0)
    andi t1, t1, -5
    bne t1, a2, fatal
    sd a2, 0(t0)
    fence rw, rw
    ret
#endif

.globl board_pte
board_pte:
    lla t0, loan_pte
    ld t1, 0(t0)
    beqz a0, .Lunmap
    bnez t1, fatal
    lla t2, window_frame
    srli t2, t2, 2
    ori t2, t2, 23
    bne a0, t2, fatal
    j .Lstore
.Lunmap:
    beqz t1, fatal
.Lstore:
    sd a0, 0(t0)
    fence rw, rw
    ret

.section .data,"aw"
.balign 8
active_root: .dword 0
.section .bss,"aw",@nobits
.balign 64
mailboxes: .space HARTS * 64
.section .rodata,"a"
greeting:
    .incbin NOCTURNE_SPLASH
    .asciz "Nocturne  RV64 Sv48  harts="
line_end: .asciz "\n"
success: .asciz "Nucleus  donation retired\n"


#ifndef CAPSULE_TEXT
#define CAPSULE_TEXT 0
#endif
.text
.globl capsule_text
capsule_text:
    li a0, CAPSULE_TEXT
    ret

// Only hart zero enters U-mode. Other harts remain on the primary root
// to acknowledge invalidations of the client's dynamic window.
.text
.globl reflection_entry
reflection_entry:
#ifdef NOCTURNE_REFLECT
    li a0, NOCTURNE_REFLECT
#else
    li a0, 0
#endif
    ret

.globl worker_text
worker_text:
#ifdef WORKER_TEXT
    li a0, WORKER_TEXT
#else
    li a0, 0
#endif
    ret

.globl select_space
select_space:
#ifdef WORKER_TEXT
    li t0, 2
    bgeu a0, t0, fatal
    lla t0, tables
    srli t0, t0, 12
    slli t1, a0, 3
    add t0, t0, t1
    addi t1, a0, 1
    slli t1, t1, 44
    or t0, t0, t1
    li t1, (9 << 60)
    or t0, t0, t1
    fence rw, rw
    csrw satp, t0
    sfence.vma
    csrr t1, satp
    bne t0, t1, fatal
    ret
#else
    j fatal
#endif
