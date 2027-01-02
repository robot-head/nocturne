// Modern VirtIO PCI at 00:05.0. Only BAR 4 is mapped in the final
// supervisor page tables. The four UC pages are at VA 0x09001000.
.text
.code64

#ifndef NOCTURNE_KEYBOARD
.globl keyboard
keyboard:
    xorl %eax, %eax
    cmpq $2, %rdi
    sete %al
    negq %rax
    ret
#endif

#ifndef NOCTURNE_NIC
.globl network
network:
    xorl %eax, %eax
    ret
#endif

#ifdef NOCTURNE_NVME
#define QUEUE_BYTES 20480
#include "nvme.S"
#else
#define QUEUE_BYTES 4096

.globl vtd_window
.globl nvme_wait
nvme_wait:
vtd_window:
    jmp stop_bad_mapping

.globl disk_capability
disk_capability:
#ifdef VOLUME_RW
    movl $4, %eax
#elif defined(VOLUME_RO)
    movl $3, %eax
#else
    xorl %eax, %eax
#endif
    ret

.globl pci_config
pci_config:
    cmpq $256, %rdi
    jae stop_bad_mapping
    testb $3, %dil
    jne stop_bad_mapping
    movl %edi, %eax
    orl $0x80002800, %eax
    movl $0xcf8, %edx
    outl %eax, %dx
    movl $0xcfc, %edx
    inl %dx, %eax
    ret

// Only named bus-master, memory-decode and INTx states are installed.
// Word writes preserve the W1C status half of this config dword.
.macro command value
    movl $0xcf8, %edx
    movl $0x80002804, %eax
    outl %eax, %dx
    movl $0xcfc, %edx
    movl $\value, %eax
    outw %ax, %dx
    inw %dx, %ax
    andl $0x407, %eax
    cmpl $\value, %eax
    jne stop_bad_mapping
.endm

.globl pci_bind
pci_bind:
    movl $0xe0000000, %eax
    cmpq %rax, %rdi
    jne stop_bad_mapping
    command 0x400
    // Check for a 16 KiB 64-bit prefetchable BAR before assigning it.
    movl $0xcf8, %edx
    movl $0x80002820, %eax
    outl %eax, %dx
    movl $0xcfc, %edx
    movl $-1, %eax
    outl %eax, %dx
    inl %dx, %eax
    cmpl $0xffffc00c, %eax
    jne stop_bad_mapping
    movl %edi, %eax
    outl %eax, %dx
    inl %dx, %eax
    cmpl $0xe000000c, %eax
    jne stop_bad_mapping
    movl $0xcf8, %edx
    movl $0x80002824, %eax
    outl %eax, %dx
    movl $0xcfc, %edx
    xorl %eax, %eax
    outl %eax, %dx
    inl %dx, %eax
    testl %eax, %eax
    jne stop_bad_mapping
    command 0x402
    movl $1, %eax
    ret

.globl disk_read
disk_read:
    cmpq $16384, %rdi
    jae stop_bad_mapping
    mfence
    cmpq $1, %rsi
    je 1f
    testb $1, %dil
    jne stop_bad_mapping
    cmpq $2, %rsi
    je 2f
    testb $3, %dil
    jne stop_bad_mapping
    cmpq $4, %rsi
    jne stop_bad_mapping
    movl 0x09001000(%rdi), %eax
    jmp 3f
1:
    movzbl 0x09001000(%rdi), %eax
    jmp 3f
2:
    movzwl 0x09001000(%rdi), %eax
3:
    lfence
    ret

.globl disk_write
disk_write:
    cmpq $16384, %rdi
    jae stop_bad_mapping
    mfence
    cmpq $1, %rsi
    je 1f
    testb $1, %dil
    jne stop_bad_mapping
    cmpq $2, %rsi
    je 2f
    testb $3, %dil
    jne stop_bad_mapping
    cmpq $4, %rsi
    jne stop_bad_mapping
    movl %edx, 0x09001000(%rdi)
    jmp 3f
1:
    cmpq $20, %rdi
    jne stop_bad_mapping
    movl %edx, %ecx
    cmpl $15, %ecx
    jne 4f
    command 0x406
4:
    movb %cl, 0x09001000(%rdi)
    jmp 3f
2:
    movw %dx, 0x09001000(%rdi)
3:
    mfence
    ret

.globl disk_reset
disk_reset:
    mfence
    movb $0, 0x09001014
    mfence
    movl $1000000, %ecx
1:
    cmpb $0, 0x09001014
    je 2f
    pause
    decl %ecx
    jnz 1b
    jmp stop_bad_mapping
2:
    mfence
    command 0x402
    mfence
    ret
#endif

.globl timebase
timebase:
    // QEMU's PC TSC is in GHz. Count units of 256 TSC ticks.
    lfence
    rdtsc
    shlq $32, %rdx
    orq %rdx, %rax
    shrq $8, %rax
    ret

.globl queue_address
queue_address:
    leaq disk_queue(%rip), %rax
    ret

.globl queue_load
queue_load:
    cmpq $QUEUE_BYTES, %rdi
    jae stop_bad_mapping
    testb $7, %dil
    jne stop_bad_mapping
    leaq disk_queue(%rip), %rax
    movq (%rax,%rdi), %rax
    lfence
    ret

.globl queue_store
queue_store:
    cmpq $QUEUE_BYTES, %rdi
    jae stop_bad_mapping
    testb $7, %dil
    jne stop_bad_mapping
    leaq disk_queue(%rip), %rax
    sfence
    movq %rsi, (%rax,%rdi)
    ret

.section .bss,"aw",@nobits
.balign 4096
disk_queue: .space QUEUE_BYTES
