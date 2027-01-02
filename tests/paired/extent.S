// Exercise the far pages of all three ELF segments on both roots.
// No padding is executed. The test calls the aligned symbol directly.
.section .text.extent,"ax"
.balign 16
.space 0xfe000
.globl extent
extent:
#ifdef __x86_64__
    movl $73, %eax
    ret
#elif defined(__aarch64__)
    mov x0, #73
    ret
#elif defined(__riscv)
    li a0, 73
    ret
#endif

.section .rodata.extent,"a"
.balign 8
.space 0x1f000
.globl far_constant
far_constant:
    .quad 73

.section .data.extent,"aw"
.balign 8
.space 0x1f000
.globl far_data
far_data:
    .quad 18
