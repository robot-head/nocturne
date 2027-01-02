// Intel VMX on a single emulated Haswell CPU. EPT presents memory
// starting at guest address 0, backed by private RAM above 32 MiB.
.section .text,"ax"
.code64
.globl guest_install
guest_install:
    cmp $(GUEST_MIB/32),%rdi
    jae fail
    mov %edi,%eax
    inc %eax
    shl $25,%eax
    cmp %rax,%rsi
    jne fail
    or $0xb7,%eax                 // 2 MiB, WB, RWX
    mov $0x200000,%edx
    jmp span
.globl guest_remove
guest_remove:
    cmp $(GUEST_MIB/32),%rdi
    jae fail
    xor %eax,%eax
    xor %edx,%edx
span:
    shl $7,%edi
    add $0x312000,%edi
    mov $16,%ecx
1:  stosq
    add %edx,%eax
    loop 1b
    ret

.globl guest_fence
guest_fence:
    cmp $1,%rsi
    jne fail
    invept ept(%rip),%rsi
    jna fail
    invvpid vpid(%rip),%rsi
    jna fail
    ret

.macro writevm field, data
    mov $\field,%ecx
    vmwrite \data,%rcx
    jna fail
.endm
.macro setup field, value
    mov $\value,%rax
    writevm \field,%rax
.endm
.macro readvm field, dst
    mov $\field,%ecx
    vmread %rcx,\dst
    jna fail
.endm
.macro control msr, field, required
    mov $\msr,%ecx
    rdmsr
    or $\required,%eax
    and %eax,%edx
    cmp %edx,%eax
    jne unsupported
    writevm \field,%rax
.endm
.macro save_msr msr, guest, host
    mov $\msr,%ecx
    rdmsr
    shl $32,%rdx
    or %rdx,%rax
    writevm \guest,%rax
    writevm \host,%rax
.endm

.globl guest_enter
guest_enter:
    push %rbp
    push %rbx
    push %r12
    push %r13
    push %r14
    push %r15
    sub $8,%rsp
    call prepare_linux

    // Deny by default. PIC, PIT, port B and the serial console are
    // exclusive to the guest while it runs. The staging disk is absent.
    mov $0x302000,%edi
    mov $1536,%ecx
    mov $-1,%rax
    rep stosq
    .irp port,0x20,0x21,0xa0,0xa1,0x40,0x41,0x42,0x43,0x61
    andb $~(1 << (\port & 7)),0x302000+(\port >> 3)
    .endr
    movb $0,0x30207f
    // EFER, STAR, LSTAR, CSTAR, SFMASK and the three FS/GS bases.
    .irp page,0x304400,0x304c00
    movb $0xe0,\page+16
    movb $0xf8,\page+32
    .endr
    movq $0x311007,0x310000
    movq $0x312007,0x311000
    setup 0x2000,0x302000
    setup 0x2002,0x303000
    setup 0x2004,0x304000
    setup 0x201a,0x31001e         // WB EPT, four levels
    setup 0,1                     // VPID 1
    control 0x48d,0x4000,0
    control 0x48e,0x4002,0x92000080  // HLT, bitmaps and secondary controls
    control 0x48b,0x401e,0x22       // EPT and VPID
    control 0x48f,0x400c,0x3c0200   // host long mode, PAT and EFER
    control 0x490,0x4012,0xc200
    save_msr 0x277,0x2804,0x2c00
    save_msr 0xc0000080,0x2806,0x2c02
    setup 0x2800,-1               // no shadow VMCS
    // Host return state, with CR4.VMXE masked from the guest.
    mov %cr0,%rax
    writevm 0x6c00,%rax
    writevm 0x6800,%rax
    setup 0x6c02,0x200000
    mov %cr4,%rax
    writevm 0x6c04,%rax
    writevm 0x6804,%rax
    setup 0x6002,0x2000
    setup 0x6006,0x620
    setup 0x6c0a,0x203000
    setup 0x6c0c,gdt
    writevm 0x6c14,%rsp
    setup 0x6c16,vmexit
    setup 0xc00,16
    setup 0xc02,8
    setup 0xc04,16
    setup 0xc06,16
    setup 0xc0c,24
    // Linux CR3, TR, GDT, DR7, RSP, RIP, RFLAGS.
    setup 0x6802,0x10000
    setup 0x6814,0x9000
    setup 0x6816,0x8000
    setup 0x681a,0x400
    setup 0x681c,0x70000
    setup 0x681e,0x1000200
    setup 0x6820,2
    .irp i,0,1,2,3,4,5
    setup 0x4800+2*\i,0xffffffff
    .if \i == 1
    setup 0x800+2*\i,16
    setup 0x4814+2*\i,0xa09b
    .else
    setup 0x800+2*\i,24
    setup 0x4814+2*\i,0xc093
    .endif
    .endr
    setup 0x80e,32
    setup 0x480e,0x67
    setup 0x4810,47
    setup 0x4820,0x10000
    setup 0x4822,0x8b
    fxsave64 0x305000
    movw $0x37f,0x306000
    movl $0x1f80,0x306018
    fxrstor64 0x306000
    .irp r,eax,ebx,ecx,edx,ebp,edi,r8d,r9d,r10d,r11d,r12d,r13d,r14d,r15d
    xor %\r,%\r
    .endr
    mov $0x90000,%esi
    vmlaunch
    jmp fault

// Hardware reloads the private host stack. No guest stack pointer
// or guest-selected memory is passed to Vesper.
vmexit:
    .irp r,r15,r14,r13,r12,r11,r10,r9,r8,rdi,rsi,rbp,rsp,rbx,rdx,rcx,rax
    push %\r
    .endr
    fxsave64 0x306000
    fxrstor64 0x305000
    readvm 0x4402,%rdi
    readvm 0x6400,%rsi
    readvm 0x6820,%rdx
    call vesper_hv_vm_action
    test %eax,%eax
    jz fault
    cmp $1,%eax
    je stopped
    cmp $2,%eax
    je feature
    cmp $3,%eax
    je advance
    cmp $4,%eax
    je zero_msr
    cmp $5,%eax
    je in_byte
    cmp $6,%eax
    je in_word
    cmp $7,%eax
    jne fault
    movq $0,(%rsp)
    jmp advance
zero_msr:
    movq $0,(%rsp)
    movq $0,16(%rsp)
    jmp advance
in_byte:
    movb $0,(%rsp)
    jmp advance
in_word:
    movw $0,(%rsp)
    jmp advance
feature:
    mov (%rsp),%eax
    mov %eax,%r12d
    mov 8(%rsp),%ecx
    cpuid
    mov %eax,%r13d
    mov %ecx,%r14d
    mov %edx,%r15d
    .macro filter part, value, offset
        mov %r12d,%edi
        mov $\part,%esi
        mov \value,%edx
        call vesper_hv_vm_cpuid
        mov %rax,\offset(%rsp)
    .endm
    filter 0,%r13d,0
    filter 1,%ebx,24
    filter 2,%r14d,8
    filter 3,%r15d,16
advance:
    readvm 0x681e,%rax
    readvm 0x440c,%rdx
    add %rdx,%rax
    writevm 0x681e,%rax
    fxrstor64 0x306000
    pop %rax
    pop %rcx
    pop %rdx
    pop %rbx
    add $8,%rsp
    .irp r,rbp,rsi,rdi,r8,r9,r10,r11,r12,r13,r14,r15
    pop %\r
    .endr
    vmresume
fault:
    mov $1,%eax
    jmp leave
stopped:
    xor %eax,%eax
leave:
    readvm 0x6c14,%rsp
    fxrstor64 0x305000
    add $8,%rsp
    pop %r15
    pop %r14
    pop %r13
    pop %r12
    pop %rbx
    pop %rbp
    ret

.section .rodata,"a"
.balign 16
ept: .quad 0x31001e,0
vpid: .quad 1,0
