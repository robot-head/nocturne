// Export the three-word system call ABI as a regular C call.
#ifdef NOCTURNE_DISPLAY
#define invoke invoke_raw
#endif
.section .entry,"ax"
.globl _start
.globl invoke
_start:
#ifdef __x86_64__
    endbr64
    call task
    ud2
invoke:
    pushq %rbx
    movq %rsi, %rax
    movq %rdx, %rbx
    movq %rcx, %rdx
    int $0x80
    popq %rbx
    ret
#elif defined(__aarch64__)
    hint #34                    // BTI c where supported
    bl task
    brk #0
invoke:
    mov x17, x0
    mov x10, x1
    mov x11, x2
    mov x12, x3
    svc #0
    mov x0, x10
    ret
#elif defined(__riscv)
    .option norelax
    call task
    unimp
invoke:
    mv a7, a0
    mv a0, a1
    mv a1, a2
    mv a2, a3
    ecall
    ret
#else
#error "unsupported task ABI"
#endif
