ENTRY(_start)
SECTIONS {
    . = KERNEL;
    .text : {
        KEEP(*(.boot))
        *(.text .text.*)
    }
    .rodata : { *(.rodata .rodata.*) }
    .data : { *(.data .data.* .got .got.* .sdata .sdata.*) }
    .bss (NOLOAD) : ALIGN(16) {
        bss_begin = .;
        *(.bss .bss.* .sbss .sbss.* COMMON)
        . = ALIGN(16);
        bss_end = .;
    }
    ASSERT(bss_end <= KERNEL + 0x80000, "monitor overlaps stage-2 tables")
    /DISCARD/ : { *(.comment .eh_frame* .note* .riscv.attributes) }
}
