// Coherent DMA and VirtIO MMIO operations for the disposable block test.
// Only the image built with DISK_TEST installs a block device capability.
.option nopic
.option norelax
.text
.globl disk_capability
disk_capability:
#ifdef DISK_TEST
    li a0, 1
#else
    li a0, 0
#endif
    ret

.globl timebase
timebase:
    rdtime a0
    ret

.globl disk_read
disk_read:
    li t0, 4096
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
    li t0, 4096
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

.globl queue_address
queue_address:
    lla a0, disk_queue
    ret

.globl queue_load
queue_load:
    li t0, 4096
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
    li t0, 4096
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
disk_queue: .space 4096
