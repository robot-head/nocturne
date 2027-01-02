// A fixed-size read-only extent. The launcher fills it after linking
// so the compiler cache never receives argv, stdin or random stack bytes.
.section .rodata,"a"
.balign 8
.globl launch
launch:
    .ascii "NOC-SENTRY-DATA1"
    .space 122880 - 16
