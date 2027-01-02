// Minimal Arm64 Image. The runner writes the test address at offset 64.
.text
.globl _start
_start:
    b start
    nop
    .quad 0, 4096, 10
    .space 24
    .long 0x644d5241, 0
address: .quad 0
start:
    mrs x1, CurrentEL
    cmp x1, #4
    b.ne bad
    ldr w1, [x0]
    ldr w2, =0xedfe0dd0
    cmp w1, w2
    b.ne bad
    ldr w0, =0x84000000
    hvc #0
    cmp w0, #2
    b.ne bad
    mov x3, #0x09000000
    mov w4, #'P'
    str w4, [x3]
    ldr x1, address
    ldrb w2, [x1]
    mov w4, #'K'
    str w4, [x3]
    ldr w0, =0x84000008
    hvc #0
bad:
    ldr w0, =0x84000009
    hvc #0
    b bad
