ENTRY(_start)
PHDRS {
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
}
SECTIONS {
    . = 0x40010000;
    .text : { *(.boot) *(.text .text.*) *(.rodata .rodata.*) } :code
    . = ALIGN(16384);
    data_start = .;
    .data : { *(.data .data.* .got .got.*) } :data
    .bss (NOLOAD) : {
        *(.bss .bss.* COMMON)
        . = ALIGN(16384);
        . += 128 * 1024;
        top = .;
    } :data
    ASSERT(top <= 0x40080000, "stage overlaps Nucleus")
    /DISCARD/ : { *(.eh_frame* .comment .note* .llvm_addrsig) }
}
