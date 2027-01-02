// x86-64 UEFI only. The firmware handoff limits the ECAM page to the
// q35 NVMe at 00:05.0. The port takes over the BAR assigned by OVMF.
.globl disk_capability
disk_capability:
#ifdef VOLUME_RW
    movl $6, %eax
#else
    movl $5, %eax
#endif
    ret

// Called only under the temporary firmware identity map.
.globl pci_config
pci_config:
    movq nvme_config(%rip), %rdx
    testq %rdx, %rdx
    jz .Lmissing
    testq $3, %rdi
    jnz stop_bad_mapping
    cmpq $0xfc, %rdi
    ja stop_bad_mapping
    movl (%rdx,%rdi), %eax
    lfence
    ret
.Lmissing:
    movl $-1, %eax
    ret

.globl pci_bind
pci_bind:
    movq nvme_config(%rip), %rdx
    testq %rdx, %rdx
    jz stop_bad_mapping
    // Disable INTx, memory and bus mastering. Never clear W1C status.
    movw $0x400, 4(%rdx)
    mfence
    movzwl 4(%rdx), %eax
    andl $0x407, %eax
    cmpl $0x400, %eax
    jne stop_bad_mapping
    movl 16(%rdx), %eax
    movl 20(%rdx), %ecx
    shlq $32, %rcx
    orq %rcx, %rax
    orq $4, %rdi
    cmpq %rdi, %rax
    jne stop_bad_mapping
    // Size BAR0 with decoding disabled. Require a 64-bit, non-prefetchable
    // region between 16 KiB and 64 KiB, aligned to its own size.
    movl $-1, 16(%rdx)
    movl $-1, 20(%rdx)
    mfence
    movl 16(%rdx), %eax
    movl 20(%rdx), %ecx
    movl %edi, 16(%rdx)
    movq %rdi, %r8
    shrq $32, %r8
    movl %r8d, 20(%rdx)
    mfence
    cmpl $-1, %ecx
    jne stop_bad_mapping
    andl $-16, %eax
    negl %eax
    cmpl $16384, %eax
    jb stop_bad_mapping
    cmpl $65536, %eax
    ja stop_bad_mapping
    leal -1(%rax), %ecx
    testl %eax, %ecx
    jne stop_bad_mapping
    andq $-16, %rdi
    testq %rcx, %rdi
    jne stop_bad_mapping
    movw $0x402, 4(%rdx)
    mfence
    movq %rdx, %rax
    // ECAM is page aligned. The low nibble identifies only those
    // DRHD pages admitted by the validated firmware handoff.
    orq vtd_mask(%rip), %rax
    ret

// The final supervisor root maps one ECAM page at 0x09001000,
// BAR registers at 0x09002000 and doorbells at 0x09003000.
.globl disk_read
disk_read:
    cmpq $4, %rsi
    jne stop_bad_mapping
    cmpq $4, %rdi
    je .Lread32
    cmpq $0x1000, %rdi
    je .Lread32
    cmpq $0x1004, %rdi
    je .Lread32
    cmpq $0x101c, %rdi
    jne stop_bad_mapping
.Lread32:
    mfence
    movl 0x09001000(%rdi), %eax
    lfence
    ret

.globl disk_write
disk_write:
    cmpq $4, %rsi
    jne stop_bad_mapping
    testb $3, %dil
    jne stop_bad_mapping
    cmpq $4, %rdi
    jne .Lbar
    cmpq $0x406, %rdx
    jne stop_bad_mapping
    cmpl $1, vtd_armed(%rip)
    jne stop_bad_mapping
    mfence
    movw %dx, 0x09001004
    mfence
    ret
.Lbar:
    cmpq $0x1014, %rdi
    je .Lwrite32
    cmpq $0x1024, %rdi
    jb stop_bad_mapping
    cmpq $0x1034, %rdi
    jbe .Lwrite32
    cmpq $0x2000, %rdi
    jb stop_bad_mapping
    cmpq $0x200c, %rdi
    ja stop_bad_mapping
.Lwrite32:
    mfence
    movl %edx, 0x09001000(%rdi)
    mfence
    ret

// Only the leaf wait opens a bounded CPL0 interrupt window. The master
// PIC is masked, no syscall state is switched, and handlers touch no GPR
// or vector state. Vector zero is the admin queue, one is I/O.
.globl nvme_wait
nvme_wait:
    cmpq $1, %rdi
    ja stop_bad_mapping
    cmpl $1, vtd_armed(%rip)
    jne stop_bad_mapping
    inb $0x21, %al
    movb %al, %r8b
    movb $0xff, %al
    outb %al, $0x21
    incl %edi
    movl %edi, nvme_expected(%rip)
    // TCG can run many polling iterations while the host still has a
    // write or fdatasync in flight. Budget 2^35 TSC ticks per command.
    // Check the clock once per batch. Also bound a stalled guest clock.
    lfence
    rdtsc
    shlq $32, %rdx
    orq %rdx, %rax
    movq %rax, %r9
    movl $524288, %r10d
.Lirq_batch:
    movl $256, %ecx
.Lawait_irq:
    sti
    nop
    cli
    cmpl $0, nvme_expected(%rip)
    je .Lirq_done
    pause
    decl %ecx
    jnz .Lawait_irq
    lfence
    rdtsc
    shlq $32, %rdx
    orq %rdx, %rax
    subq %r9, %rax
    shrq $35, %rax
    jnz .Lirq_late
    decl %r10d
    jnz .Lirq_batch
.Lirq_late:
    // The Vesper bus will reset the controller and revoke the grant.
    // A timed-out write must never be retried or reported committed.
    leaq .Lirq_warning(%rip), %rsi
    subq $8, %rsp
    call nvme_diagnostic
    addq $8, %rsp
.Lirq_done:
    movb %r8b, %al
    outb %al, $0x21
    lfence
    xorl %eax, %eax
    cmpl $0, nvme_expected(%rip)
    sete %al
    movl $0, nvme_expected(%rip)
    ret

.globl nvme_admin, nvme_io, nvme_spurious
nvme_admin:
    cmpl $1, nvme_expected(%rip)
    jne stop_bad_mapping
    jmp .Lnvme_ack
nvme_io:
    cmpl $2, nvme_expected(%rip)
    jne stop_bad_mapping
.Lnvme_ack:
    cmpw $8, 8(%rsp)
    jne stop_bad_mapping
    movl $0, 0x090060b0
    movl $0, nvme_expected(%rip)
nvme_spurious:
    iretq

.pushsection .rodata
.Lirq_warning: .asciz "NVMe  MSI-X deadline expired\n"
.popsection

.pushsection .bss
.align 4
nvme_expected: .space 4
.popsection

// Fail stopped if the controller cannot quiesce. Do not release the
// outstanding DMA loan based on elapsed time.
.globl disk_reset
disk_reset:
    mfence
    movl $0, 0x09002014
    mfence
    movl $1000000, %ecx
.Lwait_idle:
    testl $1, 0x0900201c
    jz .Lquiesced
    pause
    decl %ecx
    jnz .Lwait_idle
    jmp stop_bad_mapping
.Lquiesced:
    movw $0x402, 0x09001004
    mfence
    movzwl 0x09001004, %eax
    andl $0x407, %eax
    cmpl $0x402, %eax
    jne stop_bad_mapping
    mfence
    ret
