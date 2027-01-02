OUTPUT_ARCH(riscv)
ENTRY(_start)
PHDRS {
    text PT_LOAD FLAGS(5);
    ro PT_LOAD FLAGS(4);
    rw PT_LOAD FLAGS(6);
    init PT_LOAD FLAGS(5);
}
SECTIONS {
    . = 0x80000000;
    .text : ALIGN(4096) {
        KEEP(*(.boot))
        *(.text .text.*)
    } :text
    . = ALIGN(4096);
    text_end = .;
    .rodata : { *(.rodata .rodata.* .srodata .srodata.*) } :ro
    . = ALIGN(4096);
    ro_end = .;
    .data : {
        *(.data .data.* .sdata .sdata.*)
        *(.got .got.*)
    } :rw
    .bss (NOLOAD) : ALIGN(16) {
        bss_begin = .;
        *(.bss .bss.* .sbss .sbss.* COMMON)
        . = ALIGN(4096);
        tables = .;
        . += 12 * 4096;
        bss_end = .;
        stack_guard = .;
        . += 4096;
        . += 256 * 1024;
        stack_top = .;
    } :rw
    ASSERT(stack_top <= 0x80200000, "kernel exceeds its 2 MiB slot")
    . = 0x80200000;
    .init_task : ALIGN(4096) { KEEP(*(.user)) } :init
    ASSERT(SIZEOF(.init_task) > 0 && (SIZEOF(.init_task) <= 4096 || SIZEOF(.init_task) == 0x140000 || SIZEOF(.init_task) == 0x340000), "invalid task layout")
    user_clear = 0x80200000 + 0x140000;
    worker_clear = 0x80200000 + 0x340000;
    user_limit = 0x80200000 + 0x200000;
    worker_limit = 0x80200000 + 0x400000;
    window_frame = 0x80200000 + 0x180000;
    loan_pte = tables + 7 * 4096 + ((window_frame - ADDR(.init_task)) / 4096) * 8;
    /DISCARD/ : { *(.eh_frame* .comment .note* .riscv.attributes) }
}
