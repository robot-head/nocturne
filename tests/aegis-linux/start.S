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

// clone(2) and clone3(2) return on a different stack in the child.
// A C function's epilogue cannot run there. The x86-64 kernel takes
// child_tid in the fourth register, asm-generic takes it in the fifth.
.globl start_thread3
start_thread3:
#ifdef __x86_64__
    movl $435, %eax
    jmp .Lclone
#elif defined(__aarch64__)
    mov x8, #435
    b .Lclone
#elif defined(__riscv)
    li a7, 435
    j .Lclone
#endif
.globl start_thread
start_thread:
#ifdef __x86_64__
    movq %rcx, %r10
    movl $56, %eax
.Lclone:
    syscall
    testq %rax, %rax
    jnz 1f
    call child_entry
    ud2
1:  ret
#elif defined(__aarch64__)
    mov x4, x3
    mov x3, xzr
    mov x8, #220
.Lclone:
    svc #0
    cbz x0, child_entry
    ret
#elif defined(__riscv)
    mv a4, a3
    li a3, 0
    li a7, 220
.Lclone:
    ecall
    bnez a0, 1f
    tail child_entry
1:  ret
#endif
