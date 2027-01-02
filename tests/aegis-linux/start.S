// Read the initial Linux user stack before the compiler builds a frame.
.text
.globl _start
_start:
#ifdef __x86_64__
    movq %rsp, %rdi
    call probe
    ud2
#elif defined(__aarch64__)
    mov x0, sp
    bl probe
    brk #0
#elif defined(__riscv)
    .option norelax
    mv a0, sp
    call probe
    unimp
#endif
