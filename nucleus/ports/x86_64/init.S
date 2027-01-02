// Position-independent CPL3 client. Its image, stack and temporary window
// have the same virtual addresses as those on the EL1 board.
.section .user,"ax"
.globl init
init:
#ifdef NO_HANDLER
    movq 0x100000, %rax
    jmp bad
#else
    // The boot test supplies no UART input.
    movl $4, %edi
    movl $2, %eax
    int $0x80
    cmpq $-1, %rax
    jne bad
    movl $0x580000, %r12d
    cmpq $0x600000, %rsp
    jne bad
    movl $0x4237, %r13d
    movq %r13, -32(%rsp)
    movl $0xbabe, %r15d
    movl $1, %edi
    movl $9, %eax
    movl $3, %ebx
    int $0x80
    cmpq $13, %rax
    jne bad
    xorl %eax, %eax
    int $0x80
    cmpq $129, %rax
    jne bad
    movq %rax, %r14
    movl $2, %edi
    movq %r12, %rbx
    movl $7, %edx
    int $0x80
    cmpq $22, %rax
    jne bad
    movq %r14, %rax
    movl $3, %edx
    int $0x80
    testq %rax, %rax
    jne bad
    cmpq $0, (%r12)
    jne bad
    movq %r13, (%r12)
    cmpq %r13, (%r12)
    jne bad
    movq %r14, %rax
    xorl %edx, %edx
    int $0x80
    testq %rax, %rax
    jne bad

    movl $4, %edi
    movl $4, %eax
    leaq recovered(%rip), %rbx
    int $0x80
    testq %rax, %rax
    jne bad
stale:
    movq (%r12), %rax
    jmp bad
recovered:
    cmpq $13, %rax
    jne bad
    cmpq %r12, %rbx
    jne bad
    leaq stale(%rip), %rax
    cmpq %rax, %rdx
    jne bad
    movl $4, %eax
    leaq protected(%rip), %rbx
    int $0x80
    testq %rax, %rax
    jne bad
readonly:
    movq %r13, init(%rip)
    jmp bad
protected:
    cmpq $15, %rax
    jne bad
    leaq init(%rip), %rax
    cmpq %rax, %rbx
    jne bad
    leaq readonly(%rip), %rax
    cmpq %rax, %rdx
    jne bad

    movl $4, %eax
    leaq denied(%rip), %rbx
    int $0x80
    testq %rax, %rax
    jne bad
other:
    movq 4096(%r12), %rax
    jmp bad
denied:
    cmpq $13, %rax
    jne bad
    cmpq $0x581000, %rbx
    jne bad
    leaq other(%rip), %rax
    cmpq %rax, %rdx
    jne bad

#ifdef NOCTURNE_PML5
    // Canonical only with LA57. The second PML5 slot must be empty.
    // Verify the precise high fault address survives delivery to CPL3.
    movl $4, %eax
    leaq high_fault(%rip), %rbx
    int $0x80
    testq %rax, %rax
    jne bad
    movabsq $0x1000000400000, %r11
high_read:
    movq (%r11), %rax
    jmp bad
high_fault:
    cmpq $13, %rax
    jne bad
    cmpq %r11, %rbx
    jne bad
    leaq high_read(%rip), %rax
    cmpq %rax, %rdx
    jne bad
#endif
    call nested
    cmpq %r13, -32(%rsp)
    jne bad
    cmpq $0xbabe, %r15
    jne bad
    jmp report

nested:
    leaq tick(%rip), %r11
    call *%r11
    ret
tick:
    endbr64
    // RDSSPQ leaves its destination unchanged when SHSTK is off.
    xorl %r8d, %r8d
    rdsspq %r8
    xorl %eax, %eax
    cpuid
    cmpl $7, %eax
    jb 4f
    movl $7, %eax
    xorl %ecx, %ecx
    cpuid
    testl $0x80, %ecx
    jz 4f
    cmpq $0x593ff0, %r8
    jne bad
    movq (%rsp), %rax
    cmpq (%r8), %rax
    jne bad
    movq 8(%rsp), %rax
    cmpq 8(%r8), %rax
    jne bad
    jmp 3f
4:
    testq %r8, %r8
    jne bad
3:
    xorl %eax, %eax
    int $0x80
    movq %rax, %r14
1:
    movl $32768, %ecx
2:
    decl %ecx
    jnz 2b
    xorl %eax, %eax
    int $0x80
    cmpq %r14, %rax
    jbe 1b
    xorl %eax, %eax
    rdsspq %rax
    cmpq %r8, %rax
    jne bad
    ret
report:
    leaq ok(%rip), %rsi
1:
    movzbl (%rsi), %ebx
    testl %ebx, %ebx
    jz done
    incq %rsi
    movl $1, %eax
    int $0x80
    jmp 1b
done:
    xorl %ebx, %ebx
    jmp exit
#endif
bad:
    movl $17, %ebx
exit:
    movl $4, %edi
    movl $3, %eax
    int $0x80
    jmp bad
ok: .asciz "Init  CPL3 capability, unmap, RX and timer checks passed\n"
.globl image_end
image_end:
