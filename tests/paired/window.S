// Exercise the one-shot fault upcall on the second root. The same VA
// must be readable by the client, absent here, and absent again on return.
.text
.globl read_window
.globl on_fault
.balign 4
read_window:
#ifdef __x86_64__
    pushq %rbx
.Lread:
    movq 0x420000, %rax
.Lbad:
    xorl %eax, %eax
    popq %rbx
    ret
on_fault:
    endbr64
    cmpq $13, %rax
    jne .Lbad
    cmpq $0x420000, %rbx
    jne .Lbad
    leaq .Lread(%rip), %rax
    cmpq %rax, %rdx
    jne .Lbad
    movl $1, %eax
    popq %rbx
    ret
#elif defined(__aarch64__)
    mov x9, #0x420000
.Lread:
    ldr x0, [x9]
.Lbad:
    mov x0, #0
    ret
on_fault:
    hint #34
    cmp x10, #13
    b.ne .Lbad
    mov x9, #0x420000
    cmp x11, x9
    b.ne .Lbad
    adr x9, .Lread
    cmp x12, x9
    b.ne .Lbad
    mov x0, #1
    ret
#elif defined(__riscv)
    .option norelax
    li t0, 0x420000
.Lread:
    ld a0, (t0)
.Lbad:
    li a0, 0
    ret
on_fault:
    li t0, 13
    bne a0, t0, .Lbad
    li t0, 0x420000
    bne a1, t0, .Lbad
    lla t0, .Lread
    bne a2, t0, .Lbad
    li a0, 1
    ret
#else
#error unsupported architecture
#endif
