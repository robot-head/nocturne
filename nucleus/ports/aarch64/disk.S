// QEMU virt, block function on virtio-mmio-bus.0. The supervisor maps
// one device page and limits accesses to its first 512-byte register bank.
.text

#ifndef NOCTURNE_KEYBOARD
.globl keyboard
keyboard:
    cmp x0, #2
    csetm x0, eq
    ret
#endif

#ifndef NOCTURNE_NIC
.globl network
network:
    mov x0, xzr
    ret
#endif

.globl disk_capability
disk_capability:
#ifdef VOLUME_RW
    mov x0, #4
#elif defined(VOLUME_RO)
    mov x0, #3
#else
    mov x0, #0
#endif
    ret

.globl pci_config
.globl pci_bind
.globl vtd_window
.globl nvme_wait
nvme_wait:
pci_config:
pci_bind:
vtd_window:
    b stop_bad_mapping

.globl disk_read
disk_read:
    cmp x0, #512
    b.hs stop_bad_mapping
    tst x0, #3
    b.ne stop_bad_mapping
    cmp x1, #4
    b.ne stop_bad_mapping
    ldr x3, =0x09001000
    dsb sy
    ldr w0, [x3, x0]
    dsb sy
    ret

.globl disk_write
disk_write:
    cmp x0, #512
    b.hs stop_bad_mapping
    tst x0, #3
    b.ne stop_bad_mapping
    cmp x1, #4
    b.ne stop_bad_mapping
    ldr x3, =0x09001000
    dsb sy
    str w2, [x3, x0]
    dsb sy
    ret

.globl disk_reset
disk_reset:
    ldr x0, =0x09001000
    dsb sy
    str wzr, [x0, #0x70]
    dsb sy
    mrs x1, cntpct_el0
    mrs x2, cntfrq_el0
1:
    ldr w3, [x0, #0x70]
    cbz w3, 2f
    mrs x3, cntpct_el0
    sub x3, x3, x1
    cmp x3, x2
    b.lo 1b
    b stop_bad_mapping
2:
    dsb sy
    ret

.globl timebase
timebase:
    // Scale the counter close to the controller's 10 MHz tick rate.
    mrs x0, cntpct_el0
    mrs x1, cntfrq_el0
    ldr x2, =10000000
    udiv x1, x1, x2
    cbz x1, 1f
    udiv x0, x0, x1
1:  ret

.globl queue_address
queue_address:
    ldr x0, =disk_queue
    ret

.globl queue_load
queue_load:
    cmp x0, #4096
    b.hs stop_bad_mapping
    tst x0, #7
    b.ne stop_bad_mapping
    ldr x1, =disk_queue
    add x1, x1, x0
    ldar x0, [x1]
    ret

.globl queue_store
queue_store:
    cmp x0, #4096
    b.hs stop_bad_mapping
    tst x0, #7
    b.ne stop_bad_mapping
    ldr x2, =disk_queue
    add x2, x2, x0
    stlr x1, [x2]
    ret

.section .bss,"aw",%nobits
.balign 4096
disk_queue: .space 4096
