// Enter on a stage-1 stack. Check its record before the board zeroes
// the kernel BSS and takes ownership of the task's physical arena.
.section .boot,"ax"
.global _start
_start:
    msr daifset, #15
    cbz x0, stop_bad_mapping
    cmp x1, #656
    b.ls stop_bad_mapping
    mov x2, #25232
    cmp x1, x2
    b.hi stop_bad_mapping
    sub sp, sp, #48
    stp x1, x1, [sp]
    str x0, [sp, #16]
    mov x2, sp
    stp x2, xzr, [sp, #24]
    str x1, [sp, #40]
    mov x1, x0
    add x0, sp, #24
    ldr x2, =kernel_base
    mov x3, #0x180000
    mov x4, #0x40200000
    mov x5, #0x200000
    bl vesper_apple_admit
    ldr x1, =0x40200
    cmp x0, x1
    b.ne stop_bad_mapping
    ldr x0, [sp, #16]
    bl exercise_interrupts
    add sp, sp, #48
    cbz w0, stop_bad_mapping
    b resume_board

.global exit, write
exit:
write:
    b stop_bad_mapping
