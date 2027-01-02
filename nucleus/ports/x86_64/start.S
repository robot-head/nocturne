// Legacy IDT path (§4.2). Multiboot address fields describe a flat image,
// including the zero gap between the kernel and the disjoint user page.
#ifdef NOCTURNE_PML5
#ifdef NOCTURNE_UEFI
#error Firmware must leave long mode before changing LA57
#endif
#define ROOT_OFFSET 12288
#define ROOT_SHIFT 14
#else
#define ROOT_OFFSET 0
#define ROOT_SHIFT 15
#endif
.macro task_offset
    movq %cr3, %rax
    andq $-4096, %rax
    subq $(tables + ROOT_OFFSET), %rax
    jz 1f
    cmpq $(1 << ROOT_SHIFT), %rax
    jne stop_bad_mapping
1:
.endm
#if defined(NOCTURNE_DISPLAY) || defined(NOCTURNE_REFLECT)
#include "vector.h"
#endif
.section .boot,"ax"
.code32
.globl _start
_start:
    cli
    cld
    jmp enter32
.balign 4
header:
    .long 0x1badb002, 0x10003, -(0x1badb002 + 0x10003)
    .long header, kernel_base, image_end, 0, _start
enter32:
#ifdef NOCTURNE_BOCHS
    // The reset ROM far-jumps with CS loaded but DS still covering
    // the 64 KiB ROM. Select its flat data descriptor before LGDT.
    movw $0x10, %ax
    movw %ax, %ds
#endif
    lgdt gdtr
    movw $0x10, %ax
    movw %ax, %ss
    movw %ax, %ds
    movw %ax, %es
    xorl %eax, %eax
    movl $bss_begin, %edi
    movl $stack_top, %ecx
    subl %edi, %ecx
    rep stosb
    movl $user_clear, %edi
    movl $user_limit, %ecx
    subl %edi, %ecx
    rep stosb
#ifdef WORKER_TEXT
    movl $worker_clear, %edi
    movl $worker_limit, %ecx
    subl %edi, %ecx
    rep stosb
#endif
    // Temporary supervisor-only 2 MiB identity mapping. The Vesper
    // adapter replaces this root before any unprivileged instruction.
    movl $0x70000, %edi
    movl $4096, %ecx
    rep stosl
    movl $0x71003, 0x70000
    movl $0x72003, 0x71000
    movl $0x83, 0x72000
#ifdef NOCTURNE_DISPLAY
    // Temporary supervisor-only identity mapping for clearing scanout.
    movl $0x1000083, 0x72040
#endif
#ifdef NOCTURNE_PML5
    // CR4.LA57 may change only with paging disabled. Never enter the
    // five-level image with the CPU still walking four levels.
    xorl %eax, %eax
    cpuid
    cmpl $7, %eax
    jb .Lno_la57
    movl $7, %eax
    xorl %ecx, %ecx
    cpuid
    testl $0x10000, %ecx
    jnz .Lhave_la57
.Lno_la57:
    movl $33, %eax
    outl %eax, $0xf4
1:  hlt
    jmp 1b
.Lhave_la57:
    movl $0x70003, 0x73000
#endif
    movl %cr4, %eax
    orl $0x630, %eax
#ifdef NOCTURNE_PML5
    orl $0x1000, %eax
#endif
    movl %eax, %cr4
    movl $(0x70000 + ROOT_OFFSET), %eax
    movl %eax, %cr3
    movl $0xc0000080, %ecx
    rdmsr
    orl $0x900, %eax           // EFER.LME and NXE
    wrmsr
    movl %cr0, %eax
    andl $-13, %eax
    orl $0x80010003, %eax      // paging and supervisor write protection
    movl %eax, %cr0
    .byte 0xea
    .long long_mode
    .short 8

.code64
#ifdef NOCTURNE_UEFI
// The freestanding slice checker cannot call a hosted error writer.
// Treat either of its failure exits as a rejected firmware handoff.
.globl write, exit
write:
exit:
    jmp stop_bad_mapping

// SysV bridge after ExitBootServices. The loader reserved and zeroed the
// entire kernel and both task slots. Keep its identity map only until
// prepare installs the normal supervisor root. No firmware calls remain.
.globl efi_entry
efi_entry:
    cli
    cld
    movq $stack_top, %rsp
    xor %ebp, %ebp
    lgdt gdtr(%rip)
    pushq $8
    pushq $.Lefi_cs
    lretq
.Lefi_cs:
    movw $0x10, %ax
    movw %ax, %ds
    movw %ax, %es
    movw %ax, %ss
    movq %rdi, %r12
    movq %rsi, %r13
    movq %rdx, %r14
    movq %rcx, %r15
    movq %r8, %rbx              // slot marker, zero on direct launch
    call serial_init
    movq %cr4, %rax
    testq $0x1000, %rax         // require a four-level firmware root
    jnz stop_bad_mapping
    andq $-129, %rax            // retire global firmware translations
    orq $0x630, %rax
    movq %rax, %cr4
    movl $0xc0000080, %ecx
    rdmsr
    orl $0x800, %eax            // NXE
    wrmsr
    movq %cr0, %rax
    andq $-13, %rax
    orq $0x10003, %rax
    movq %rax, %cr0
    movq %r12, %rdi
    movq %r13, %rsi
    movq %r14, %rdx
    movq %r15, %rcx
    movq %rbx, %r8
    call firmware_handoff
    testq %rax, %rax
    jz stop_bad_mapping
    xor %r12, %r12
    xor %r13, %r13
    xor %r14, %r14
    xor %r15, %r15
#endif
long_mode:
    movq $stack_top, %rsp
    xor %ebp, %ebp
    lgdt gdtr(%rip)
    fninit
    movw $104, tss+102(%rip)  // I/O bitmap beyond TSS limit denies ports
    movl $tss, %eax
    movw %ax, tss_desc+2(%rip)
    shrl $16, %eax
    movb %al, tss_desc+4(%rip)
    movb %ah, tss_desc+7(%rip)
    movw $0x28, %ax
    ltr %ax

    xorl %ecx, %ecx
1:
    movl $stop_bad_mapping, %eax
    movb $0x8e, %dl
    call gate
    incl %ecx
    cmpl $256, %ecx
    jb 1b
    movl $14, %ecx
    movl $page_fault, %eax
    call gate
    movl $32, %ecx
    movl $timer, %eax
    call gate
#ifdef NOCTURNE_NVME
    movl $0xe0, %ecx
    movl $nvme_admin, %eax
    call gate
    movl $0xe1, %ecx
    movl $nvme_io, %eax
    call gate
    movl $0xff, %ecx
    movl $nvme_spurious, %eax
    call gate
#endif
    movl $128, %ecx
    movl $service, %eax
    movb $0xee, %dl            // only INT 0x80 permits DPL3
    call gate
    lidt idtr(%rip)
#ifdef NOCTURNE_REFLECT
    // SYSCALL enters CS 8, SS 16 with interrupts and tracing masked.
    // We always return through the checked IRETQ path, never SYSRET.
    movl $0xc0000081, %ecx
    movl $8, %edx
    xorl %eax, %eax
    wrmsr
    incl %ecx
    movl $syscall_entry, %eax
    xorl %edx, %edx
    wrmsr
    movl $0xc0000084, %ecx
    movl $0x47700, %eax
    wrmsr
    movl $0xc0000080, %ecx
    rdmsr
    orl $1, %eax
    wrmsr
#endif
    call serial_init
    call enable_cet
    // OS-managed PKU is optional on the IDT path. Query hardware before
    // setting CR4.PKE. Reset to deny all nonzero keys before enabling users.
    xorl %eax, %eax
    cpuid
    cmpl $7, %eax
    jb 1f
    movl $7, %eax
    xorl %ecx, %ecx
    cpuid
    testl $8, %ecx
    jz 1f
    movq %cr4, %rax
    orq $0x400000, %rax
    movq %rax, %cr4
    movl $0xfffffffc, %edi
    call write_overlay
1:

    movl $tables, %edi
    movl $kernel_base, %esi
    movl $text_end, %edx
    movl $ro_end, %ecx
    movl $stack_guard, %r8d
    movl $stack_top, %r9d
    call vesper_hal_prepare
    testq %rax, %rax
    jnz stop_bad_mapping
#ifdef NOCTURNE_DISPLAY
    call enable_output
    testl %eax, %eax
    jz stop_bad_mapping
#endif
    movl $(tables + ROOT_OFFSET), %eax
    movq %rax, %cr3
    call enable_pcid
#ifdef NOCTURNE_NVME
    call vtd_initialize
#endif
    leaq greeting(%rip), %rsi
    call puts
    movq %cr4, %rax
    testl $0x20000, %eax
    jz 1f
    leaq tagged(%rip), %rsi
    call puts
1:
    call overlay_supported
    testl %eax, %eax
    jz 2f
    leaq active(%rip), %rsi
    call puts
2:
    movq %cr4, %rax
    testl $0x800000, %eax
    jz 3f
    movl $0x6a0, %ecx
    rdmsr
    leaq shadow_only(%rip), %rsi
    leaq both_edges(%rip), %rcx
    testl $4, %eax
    cmovnz %rcx, %rsi
    call puts
3:
    call start_clock
    movl $window_frame, %edi
    shrq $12, %rdi
    call vesper_hal_boot_entry
    testq %rax, %rax
    jnz stop_bad_mapping
    leaq passed(%rip), %rsi
    call puts
    movl $16, %eax
    jmp exit_board

gate:
    movq %rcx, %rdi
    shlq $4, %rdi
    addq $idt, %rdi
    movw %ax, (%rdi)
    movw $8, 2(%rdi)
    movb %dl, 5(%rdi)
    shrl $16, %eax
    movw %ax, 6(%rdi)
    ret

.globl overlay_supported
overlay_supported:
    movq %cr4, %rax
    shrq $22, %rax
    andl $1, %eax
    ret

.globl read_overlay
read_overlay:
    xorl %ecx, %ecx
    rdpkru
    ret

.globl write_overlay
write_overlay:
    xorl %ecx, %ecx
    xorl %edx, %edx
    movl %edi, %eax
    wrpkru
    lfence
    ret

.globl console_profile
console_profile:
#ifdef NOCTURNE_UEFI
    movl $0x103, %eax
#elif defined(NOCTURNE_PML5)
    movq %cr4, %rax
    testl $0x1000, %eax
    jz stop_bad_mapping
    movl $0x203, %eax
#else
    movl $3, %eax
#endif
    movq %cr4, %rcx
    andl $0x800000, %ecx
    shrl $7, %ecx
    orl %ecx, %eax
#ifdef NOCTURNE_BOCHS
    testl %ecx, %ecx
    jz 1f
    movl %eax, %esi
    movl $0x6a0, %ecx
    rdmsr
    andl $4, %eax
    shll $15, %eax
    orl %esi, %eax
1:
#endif
    ret
.globl architecture
architecture:
    movl $3, %eax
    ret

.globl install
install:
    cmpq $13, %rdi
    jae stop_bad_mapping
    cmpq $512, %rsi
    jae stop_bad_mapping
    shlq $12, %rdi
    movq %rdx, tables(%rdi,%rsi,8)
    ret

// CR3 now names the new client root, with all twelve low bits clear.
// Drop any inherited PCID mode before choosing a supported policy.
// Tags 1 and 2 have fixed owners until this CPU shuts down.
enable_pcid:
    movq %cr4, %rax
    btrq $17, %rax
    jnc 1f
    movq %rax, %cr4
1:  pushq %rbx
    xorl %eax, %eax
    cpuid
    cmpl $7, %eax
    jb 2f
    movl $1, %eax
    cpuid
    testl $0x20000, %ecx           // PCID
    jz 2f
    movl $7, %eax
    xorl %ecx, %ecx
    cpuid
    testl $0x400, %ebx             // INVPCID
    jz 2f
    movq %cr4, %rax
    btsq $17, %rax
    movq %rax, %cr4
    pushq $0
    pushq $0
    movl $2, %eax
    invpcid (%rsp), %rax           // All contexts, including globals
    addq $16, %rsp
    movl $(tables + ROOT_OFFSET + 1), %eax
    movq %rax, %cr3
2:  popq %rbx
    ret

.globl invalidate
invalidate:
    // The low 12 bits of the aligned Vesper operand carry the
    // logical ASID. A supervisor may edit an inactive worker root.
    movl %edi, %edx
    andl $4095, %edx
    andq $-4096, %rdi
    cmpl $1, %edx
    jb stop_bad_mapping
    cmpl $2, %edx
    ja stop_bad_mapping
    movq %cr4, %rax
    testl $0x20000, %eax
    jz 1f
    pushq $0
    pushq %rdx
    movl $1, %eax
    invpcid (%rsp), %rax           // Single context, including inactive tags
    addq $16, %rsp
    ret
1:
    invlpg (%rdi)
    ret

serial_init:
    movw $0x3f9, %dx
    xorl %eax, %eax
    outb %al, %dx
    movw $0x3fb, %dx
    movb $0x80, %al
    outb %al, %dx
    movw $0x3f8, %dx
    movb $1, %al
    outb %al, %dx
    incw %dx
    movb $0, %al
    outb %al, %dx
    movw $0x3fb, %dx
    movb $3, %al
    outb %al, %dx
    ret

// COM1 line status, bit 0. Never wait in supervisor mode for input.
.globl poll_byte
poll_byte:
    movw $0x3fd, %dx
    inb %dx, %al
    testb $1, %al
    jz .Lno_input
    movw $0x3f8, %dx
    inb %dx, %al
    movzbl %al, %eax
    ret
.Lno_input:
    movq $-1, %rax
    ret

.globl put_byte
put_byte:
    movw $0x3fd, %dx
1:
    inb %dx, %al
    testb $32, %al
    jz 1b
    movw $0x3f8, %dx
    movl %edi, %eax
    outb %al, %dx
    ret
#ifdef NOCTURNE_NVME
.globl nvme_diagnostic
nvme_diagnostic:
#endif
puts:
    movzbl (%rsi), %edi
    incq %rsi
    testb %dil, %dil
    jz 1f
    call put_byte
    jmp puts
1:
    ret

.globl stop_bad_mapping
stop_bad_mapping:
    cli
    movl $'!', %edi
    call put_byte
    movl $32, %eax
exit_board:
#ifdef NOCTURNE_BOCHS
    movw $0x3fd, %dx
1:  inb %dx, %al
    testb $0x40, %al
    jz 1b
    movw $0x8900, %dx
    leaq poweroff(%rip), %rsi
    movl $8, %ecx
    rep outsb
#else
    outl %eax, $0xf4
#endif
1:
    hlt
    jmp 1b

start_clock:
    // Remap 8259s and enable only PIT IRQ0. The NVMe wait masks the PIC.
    movb $0x11, %al
    outb %al, $0x20
    outb %al, $0xa0
    movb $0x20, %al
    outb %al, $0x21
    movb $0x28, %al
    outb %al, $0xa1
    movb $4, %al
    outb %al, $0x21
    movb $2, %al
    outb %al, $0xa1
    movb $1, %al
    outb %al, $0x21
    outb %al, $0xa1
    movb $0xfe, %al
    outb %al, $0x21
    movb $0xff, %al
    outb %al, $0xa1
    movb $0x34, %al
    outb %al, $0x43
    movw $11932, %ax
    outb %al, $0x40
    movb %ah, %al
    outb %al, $0x40
    ret

// Save the kernel stack in TSS.RSP0 before IRETQ. A privilege change
// enters on that stack regardless of the user value of RSP.
#include "cet.h"
.globl run_user
run_user:
    cmpq $36, %rsi
    jne stop_bad_mapping
#ifdef NOCTURNE_UEFI
    // Only the one-shot OVMF trial arms the QEMU watchdog. The first
    // ring-3 dispatch means the supervisor and address spaces are ready.
    cmpl $0, trial_watchdog(%rip)
    je .Ldispatch
    movw $0x441, %dx
    xorl %eax, %eax
    outb %al, %dx
    movl $0, trial_watchdog(%rip)
.Ldispatch:
#endif
    pushq %rbp
    pushq %rbx
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    pushq %rdi
    movq %rsp, tss+4(%rip)
#ifndef NOCTURNE_REFLECT
    call restore_ssp
#endif
    movq 248(%rdi), %rax
    andq $0x8d5, %rax          // preserve arithmetic flags only
    orq $0x202, %rax
    pushq $0x1b
    pushq 16(%rdi)
    pushq %rax
    pushq $0x23
    pushq 256(%rdi)
#if defined(NOCTURNE_DISPLAY) || defined(NOCTURNE_REFLECT)
    fxsave64 kernel_vectors(%rip)
    vector_context
    fxrstor64 user_vectors(%rax)
#else
    movq %cr0, %rax
    orq $8, %rax               // disable FP/SIMD in the scalar profile
    movq %rax, %cr0
#endif
    movw $0x1b, %ax
    movw %ax, %ds
    movw %ax, %es
#ifdef NOCTURNE_REFLECT
    movq 120(%rdi), %rax
    cmpq $0x600000, %rax
    jae stop_bad_mapping
    movl $0xc0000100, %ecx     // IA32_FS_BASE, always below 6 MiB
    xorl %edx, %edx
    wrmsr
#endif
    movq (%rdi), %rcx
    movq 8(%rdi), %rsi
    movq 24(%rdi), %rbp
    movq 32(%rdi), %r8
    movq 40(%rdi), %r9
    movq 48(%rdi), %r10
    movq 56(%rdi), %r11
    movq 64(%rdi), %r12
    movq 72(%rdi), %r13
    movq 80(%rdi), %rax
    movq 88(%rdi), %rbx
    movq 96(%rdi), %rdx
    movq 104(%rdi), %r14
    movq 112(%rdi), %r15
    movq 136(%rdi), %rdi
    iretq

#ifdef NOCTURNE_REFLECT
// Single CPU and no interruptible window. Save user RSP without
// dereferencing it, then synthesize the same frame as the IDT gate.
syscall_entry:
    movq %rsp, saved_usp(%rip)
    movq tss+4(%rip), %rsp
    pushq $0x1b
    pushq saved_usp(%rip)
    pushq %r11
    pushq $0x23
    pushq %rcx
#endif
service:
    pushq $0
    pushq $128
    jmp save
timer:
    pushq $0
    pushq $32
    jmp save
page_fault:
    pushq $14                  // hardware has already pushed an error code
save:
    cmpw $0x23, 24(%rsp)       // CPL0 traps have no suspended user context
    jne stop_bad_mapping
    clts
    cld
    pushq %rax
#if defined(NOCTURNE_DISPLAY) || defined(NOCTURNE_REFLECT)
    vector_context
    fxsave64 user_vectors(%rax)
    fxrstor64 kernel_vectors(%rip)
#endif
    movq 64(%rsp), %rax
    movq %rcx, (%rax)
    movq %rsi, 8(%rax)
    movq %rbp, 24(%rax)
    movq %r8, 32(%rax)
    movq %r9, 40(%rax)
    movq %r10, 48(%rax)
    movq %r11, 56(%rax)
    movq %r12, 64(%rax)
    movq %r13, 72(%rax)
    movq %rbx, 88(%rax)
    movq %rdx, 96(%rax)
    movq %r14, 104(%rax)
    movq %r15, 112(%rax)
    movq %rdi, 136(%rax)
    movq (%rsp), %rcx
    movq %rcx, 80(%rax)
    movq 48(%rsp), %rcx
    movq %rcx, 16(%rax)
    movq 40(%rsp), %rcx
    movq %rcx, 248(%rax)
    movq 24(%rsp), %rcx
    movq %rcx, 256(%rax)
    movq 32(%rsp), %rcx
    movq %rcx, 264(%rax)
    movq 8(%rsp), %rcx
    movq %rcx, 272(%rax)
    movq %cr2, %rdx
    movq %rdx, 280(%rax)
#ifndef NOCTURNE_REFLECT
    call save_ssp
    movq 8(%rsp), %rcx
#endif
#ifdef NOCTURNE_REFLECT
    // Never run the board handler with a peer's TLS base.
    movq %rcx, %rsi
    movl $0xc0000100, %ecx
    xorl %edx, %edx
    xorl %eax, %eax
    wrmsr
    movq %rsi, %rcx
#endif
    cmpq $32, %rcx
    jne 1f
    movb $32, %al
    outb %al, $0x20
1:
    movq 16(%rsp), %rax
    addq $72, %rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %rbx
    popq %rbp
    ret

.section .rodata,"a"
greeting:
    .incbin NOCTURNE_SPLASH
#ifdef NOCTURNE_PML5
    .asciz "Nocturne  x86-64  IDT  PML5\n"
#else
    .asciz "Nocturne  x86-64  IDT  PML4\n"
#endif
active: .asciz "Isolation  PKRU\n"
tagged: .asciz "Translation  PCID  INVPCID\n"
shadow_only: .asciz "Isolation  CET SHSTK\n"
both_edges: .asciz "Isolation  CET SHSTK IBT\n"
#ifdef NOCTURNE_BOCHS
poweroff: .ascii "Shutdown"
#endif
passed: .asciz "Nucleus  donation retired\n"
.balign 8
gdtr:
    .word gdt_end - gdt - 1
    .quad gdt
idtr:
    .word 4095
    .quad idt
.section .data,"aw"
.balign 8
gdt:
    .quad 0, 0x00af9a000000ffff, 0x00cf92000000ffff
    .quad 0x00cff2000000ffff, 0x00affa000000ffff
tss_desc:
    .quad 0x0000890000000067, 0
gdt_end:
.section .bss,"aw",@nobits
.balign 16
tss: .space 104
.balign 16
idt: .space 4096
#ifdef NOCTURNE_REFLECT
saved_usp: .space 8
#endif


#ifndef CAPSULE_TEXT
#define CAPSULE_TEXT 0
#endif
.text
.globl capsule_text
capsule_text:
    movl $CAPSULE_TEXT, %eax
    ret

.text
.code64
.globl reflection_entry
reflection_entry:
#ifdef NOCTURNE_REFLECT
    movl $NOCTURNE_REFLECT, %eax
#else
    xorl %eax, %eax
#endif
    ret

.globl worker_text
worker_text:
#ifdef WORKER_TEXT
    movabsq $WORKER_TEXT, %rax
#else
    xorl %eax, %eax
#endif
    ret

// Untagged roots flush on every switch. With PCID the two private
// roots have fixed tags, and leaf edits invalidate the affected tag.
.globl select_space
select_space:
#ifdef WORKER_TEXT
    cmpq $2, %rdi
    jae stop_bad_mapping
    leaq 1(%rdi), %rdx
    shlq $ROOT_SHIFT, %rdi
    leaq tables+ROOT_OFFSET(%rdi), %rax
    movq %cr4, %rcx
    testl $0x20000, %ecx
    jz 1f
    orq %rdx, %rax
    btsq $63, %rax
1:
    movq %rax, %cr3
    ret
#else
    jmp stop_bad_mapping
#endif

// Never copy a user-supplied FXRSTOR image. The peer is stopped, so
// the second user_vectors slot contains its complete architectural
// state. Only that slot and four private kernel banks participate.
.globl peer_context
peer_context:
#ifdef NOCTURNE_REFLECT
    movq %rdi, %rdx
    shrq $2, %rdi
    andq $3, %rdi
    shlq $9, %rdi
    leaq peer_vectors(%rdi), %rdi
    leaq user_vectors+512(%rip), %rsi
    movl $64, %ecx
    cld
    rep movsq
    testl $16, %edx
    jnz 1f                    // child inherits the current image
    andq $3, %rdx
    shlq $9, %rdx
    leaq peer_vectors(%rdx), %rsi
    leaq user_vectors+512(%rip), %rdi
    movl $64, %ecx
    rep movsq
1:  ret
.pushsection .bss,"aw",@nobits
.balign 16
peer_vectors: .space 4*512
.popsection
#else
    jmp stop_bad_mapping
#endif

#include "../tile-off.h"
