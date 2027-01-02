// Exercise the one-shot fault upcall. The supervisor inspection aliases
// are inaccessible in both tasks. User surfaces are private to the client.
#ifdef INSPECT_PROBE
#define TEST_VA INSPECT_PROBE
#elif defined(DISPLAY_PROBE)
#define TEST_VA 0x800000
#else
#define TEST_VA 0x580000
#endif
.text
.globl read_window
.globl on_fault
.balign 4
read_window:
#ifdef __x86_64__
    pushq %rbx
.Lread:
    movq TEST_VA, %rax
.Lbad:
    xorl %eax, %eax
    popq %rbx
    ret
on_fault:
    endbr64
    cmpq $13, %rax
    jne .Lbad
    cmpq $TEST_VA, %rbx
    jne .Lbad
    leaq .Lread(%rip), %rax
    cmpq %rax, %rdx
    jne .Lbad
    movl $1, %eax
    popq %rbx
    ret
#elif defined(__aarch64__)
    mov x9, #TEST_VA
.Lread:
    ldr x0, [x9]
.Lbad:
    mov x0, #0
    ret
on_fault:
    hint #34
    cmp x10, #13
    b.ne .Lbad
    mov x9, #TEST_VA
    cmp x11, x9
    b.ne .Lbad
    adr x9, .Lread
    cmp x12, x9
    b.ne .Lbad
    mov x0, #1
    ret
#elif defined(__riscv)
    .option norelax
    li t0, TEST_VA
.Lread:
    ld a0, (t0)
.Lbad:
    li a0, 0
    ret
on_fault:
    li t0, 13
    bne a0, t0, .Lbad
    li t0, TEST_VA
    bne a1, t0, .Lbad
    lla t0, .Lread
    bne a2, t0, .Lbad
    li a0, 1
    ret
#else
#error unsupported architecture
#endif
