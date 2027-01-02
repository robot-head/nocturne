// Test-only PT_INTERP and PIE entry points, with no libc dependency.
// Seal both relocation pages, then issue the exit call from the second
// RX extent. Optional writes must fault even after a second transition.
.text
.globl _start
_start:
#ifdef __x86_64__
#ifdef INTERPRETER
    mov $0x404000, %edi
    mov $16384, %esi
    mov $1, %edx
    mov $10, %eax
    syscall
    test %rax, %rax
    jne 1f
    mov $0x504000, %edi
    mov $10, %eax
    syscall
    test %rax, %rax
    jne 1f
    mov $0x500400, %eax
    jmp *%rax
#else
    cmpq $3, (%rsp)
    jne 2f
    movb $1, 0x504800
2:  cmpq $4, (%rsp)
    jne 3f
    movb $1, 0x404800
3:  mov $42, %edi
    mov $60, %eax
    syscall
#endif
1:  ud2
#elif defined(__aarch64__)
#ifdef INTERPRETER
    mov x0, #0x400000
    add x0, x0, #4, lsl #12
    mov x1, #16384
    mov x2, #1
    mov x8, #226
    svc #0
    cbnz x0, 1f
    mov x0, #0x500000
    add x0, x0, #4, lsl #12
    svc #0
    cbnz x0, 1f
    mov x3, #0x500000
    add x3, x3, #0x400
    br x3
#else
    ldr x4, [sp]
    cmp x4, #3
    b.ne 2f
    mov x3, #0x500000
    str x4, [x3, #0x4800]
2:  cmp x4, #4
    b.ne 3f
    mov x3, #0x400000
    str x4, [x3, #0x4800]
3:  mov x0, #42
    mov x8, #93
    svc #0
#endif
1:  brk #0
#else
    .option norelax
#ifdef INTERPRETER
    li a0, 0x404000
    li a1, 16384
    li a2, 1
    li a7, 226
    ecall
    bnez a0, 1f
    li a0, 0x504000
    ecall
    bnez a0, 1f
    li a3, 0x500400
    jr a3
#else
    ld a4, 0(sp)
    li a5, 3
    bne a4, a5, 2f
    li a3, 0x504800
    sd a4, 0(a3)
2:  li a5, 4
    bne a4, a5, 3f
    li a3, 0x404800
    sd a4, 0(a3)
3:  li a0, 42
    li a7, 93
    ecall
#endif
1:  unimp
#endif
