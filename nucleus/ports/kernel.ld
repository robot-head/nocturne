ENTRY(_start)
PHDRS {
    text PT_LOAD FLAGS(5);
    ro PT_LOAD FLAGS(4);
    rw PT_LOAD FLAGS(6);
    init PT_LOAD FLAGS(5);
}
SECTIONS {
    granule = DEFINED(ARM16) ? 16384 : 4096;
    . = KERNEL;
    kernel_base = .;
    .text : {
        KEEP(*(.boot))
        *(.text .text.*)
    } :text
    . = ALIGN(granule);
    text_end = .;
    .rodata : { *(.rodata .rodata.*) } :ro
    . = ALIGN(granule);
    ro_end = .;
    .data : { *(.data .data.* .got .got.*) } :rw
    .bss (NOLOAD) : ALIGN(16) {
        bss_begin = .;
        *(.bss .bss.* COMMON)
        . = ALIGN(granule);
        tables = .;
        . += 13 * granule;
        stack_guard = .;
        . += granule;
        . += 256 * 1024;
        stack_top = .;
    } :rw
    ASSERT(stack_top <= ((KERNEL & ~0x1fffff) + 0x200000), "kernel overflows L3 table")
    . = USER_IMAGE;
    .init_task : ALIGN(4096) { KEEP(*(.user)) } :init
    ASSERT(SIZEOF(.init_task) > 0 && (SIZEOF(.init_task) <= 4096 || SIZEOF(.init_task) == 0x140000 || SIZEOF(.init_task) == 0x340000), "invalid task layout")
    user_clear = USER_IMAGE + 0x140000;
    worker_clear = USER_IMAGE + 0x340000;
    user_limit = USER_IMAGE + 0x200000;
    worker_limit = USER_IMAGE + 0x400000;
    window_frame = USER_IMAGE + 0x180000;
    /DISCARD/ : { *(.eh_frame* .comment .note* .llvm_addrsig .ARM.attributes) }
}
