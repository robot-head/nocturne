// The board grants one sector to the acceptance fixture, or a bounded
// VirtIO volume to an explicitly selected shell. Default images get none.
.option nopic
.option norelax
.text

#ifndef NOCTURNE_KEYBOARD
.globl keyboard
keyboard:
    addi a0, a0, -2
    seqz a0, a0
    neg a0, a0
    ret
#endif

#ifndef NOCTURNE_NIC
.globl network
network:
    li a0, 0
    ret
#endif

.globl disk_capability
disk_capability:
#ifdef NVME_TEST
    li a0, 2
#define MMIO_SIZE 12288
#define QUEUE_SIZE 20480
#else
#define MMIO_SIZE 4096
#define QUEUE_SIZE 4096
#ifdef VOLUME_RW
    li a0, 4
#elif defined(VOLUME_RO)
    li a0, 3
#elif defined(DISK_TEST)
    li a0, 1
#else
    li a0, 0
#endif
#endif
    ret

.globl timebase
timebase:
    rdtime a0
    ret

.globl disk_read
disk_read:
    li t0, MMIO_SIZE
    bgeu a0, t0, fatal
    andi t0, a0, 3
    bnez t0, fatal
    li t0, 0x10001000
    add t0, t0, a0
    fence iorw, iorw
    lwu a0, 0(t0)
    fence iorw, iorw
    ret

.globl disk_write
disk_write:
    li t0, MMIO_SIZE
    bgeu a0, t0, fatal
    andi t0, a0, 3
    bnez t0, fatal
    li t0, 0x10001000
    add t0, t0, a0
    fence iorw, iorw
    sw a1, 0(t0)
    fence iorw, iorw
    ret

// If reset does not complete the board must stop with the loan still held.
.globl disk_reset
disk_reset:
#ifdef NVME_TEST
    li t0, 0x10002000
    fence iorw, iorw
    sw zero, 0x14(t0)       // CC.EN = 0
    fence iorw, iorw
    rdtime t2
    li t3, 10000000
1:  lw t1, 0x1c(t0)         // CSTS.RDY must fall before queue reuse.
    andi t1, t1, 1
    beqz t1, 2f
    rdtime t1
    sub t1, t1, t2
    bltu t1, t3, 1b
    j fatal
2:  fence iorw, iorw
    li t0, 0x10001000
    li t1, 0x402            // Clear PCI command Bus Master Enable.
    sw t1, 4(t0)
    fence iorw, iorw
    lwu t1, 4(t0)
    andi t1, t1, 4
    bnez t1, fatal
    fence iorw, iorw
    ret
#else
    li t0, 0x10001000
    fence iorw, iorw
    sw zero, 0x70(t0)
    fence iorw, iorw
    rdtime t2
    li t3, 10000000
1:  lw t1, 0x70(t0)
    beqz t1, 2f
    rdtime t1
    sub t1, t1, t2
    bltu t1, t3, 1b
    j fatal
2:  fence iorw, iorw
    ret

#endif

.globl queue_address
queue_address:
    lla a0, disk_queue
    ret

.globl queue_load
queue_load:
    li t0, QUEUE_SIZE
    bgeu a0, t0, fatal
    andi t0, a0, 7
    bnez t0, fatal
    lla t0, disk_queue
    add t0, t0, a0
    ld a0, 0(t0)
    fence r, rw
    ret

.globl queue_store
queue_store:
    li t0, QUEUE_SIZE
    bgeu a0, t0, fatal
    andi t0, a0, 7
    bnez t0, fatal
    lla t0, disk_queue
    add t0, t0, a0
    fence rw, w
    sd a1, 0(t0)
    ret

.section .bss,"aw",@nobits
.balign 4096
disk_queue: .space QUEUE_SIZE
