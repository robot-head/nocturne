// 64 KiB PC reset ROM
.text
.code16
.globl _start
_start:
    cli
    cld
    mov %cs,%ax
    mov %ax,%ds
    mov $2,%al
    outb %al,$0x92
    lgdtl (ptr-_start)
    mov %cr0,%eax
    or $1,%eax
    mov %eax,%cr0
    .byte 0x66,0xea
    .long 0x100000
    .word 8
.balign 8
gdt:
    .quad 0,0x00cf9b000000ffff,0x00cf93000000ffff
ptr: .word 23
    .long gdt
.org 0xfff0
    ljmp $0xf000,$0
.org 0x10000
