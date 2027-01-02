// One page of position-independent EL0 code. Only the two Vesper syscall
// words and the timer expose kernel services to this task.
.section .user,"ax"
.globl init
init:
#ifdef NO_HANDLER
    mov x1, #0x09000000
    ldr w0, [x1]
    b bad
#else
    // The boot test supplies no UART input.
    mov x17, #4
    mov x10, #2
    svc #0
    cmn x10, #1
    b.ne bad
    mov x19, #0x580000
    mov x9, #0x600000
    cmp sp, x9
    b.ne bad
    mov x20, #0x4237
    str x20, [sp, #-8]
    mov x2, #0xbabe
    mov x17, #1
    mov x10, #9
    mov x11, #3
    svc #0
    cmp x10, #13
    b.ne bad
    mov x10, #0
    svc #0
    cmp x10, #129
    b.ne bad
    mov x21, x10
    mov x17, #2
    mov x11, x19
    mov x12, #7
    svc #0
    cmp x10, #22
    b.ne bad
    mov x10, x21
    mov x12, #3
    svc #0
    cbnz x10, bad
    ldr x0, [x19]
    cbnz x0, bad
    str x20, [x19]
    ldr x0, [x19]
    cmp x0, x20
    b.ne bad
#ifdef NOCTURNE_ARM16
    // All 16 KiB belong to the task together, including the last word.
    ldr x0, [x19, #16376]
    cbnz x0, bad
    str x20, [x19, #16376]
    ldr x0, [x19, #16376]
    cmp x0, x20
    b.ne bad
#endif
    mov x10, x21
    mov x12, #0
    svc #0
    cbnz x10, bad

    mov x17, #4
    mov x10, #4
    adr x11, recovered
    svc #0
    cbnz x10, bad
stale:
    ldr x0, [x19]
    b bad
recovered:
    cmp x10, #13
    b.ne bad
    cmp x11, x19
    b.ne bad
    adr x0, stale
    cmp x12, x0
    b.ne bad
    mov x10, #4
    adr x11, protected
    svc #0
    cbnz x10, bad
    adr x0, init
readonly:
    str x20, [x0]
    b bad
protected:
    cmp x10, #15
    b.ne bad
    adr x0, init
    cmp x11, x0
    b.ne bad
    adr x0, readonly
    cmp x12, x0
    b.ne bad

    mov x10, #4
    adr x11, denied
    svc #0
    cbnz x10, bad
#ifdef NOCTURNE_ARM16
    add x0, x19, #16384
#else
    add x0, x19, #4096
#endif
other:
    ldr x1, [x0]
    b bad
denied:
    cmp x10, #13
    b.ne bad
    cmp x11, x0
    b.ne bad
    adr x0, other
    cmp x12, x0
    b.ne bad

    mov x10, #0
    svc #0
    mov x22, x10
1:
    mov x23, #32768
2:
    subs x23, x23, #1
    b.ne 2b
    mov x10, #0
    svc #0
    cmp x10, x22
    b.ls 1b
    ldr x0, [sp, #-8]
    cmp x0, x20
    b.ne bad
    mov x0, #0xbabe
    cmp x0, x2
    b.ne bad

    adr x22, ok
1:
    ldrb w11, [x22], #1
    cbz w11, done
    mov x10, #1
    svc #0
    b 1b
done:
    mov x11, #0
    b exit
#endif
bad:
    mov x11, #17
exit:
    mov x17, #4
    mov x10, #3
    svc #0
    b bad
ok: .asciz "Init  EL0 capability, unmap, RX and timer checks passed\n"
