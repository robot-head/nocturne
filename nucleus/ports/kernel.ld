ENTRY(_start)
PHDRS {
    text PT_LOAD FLAGS(5);
    ro PT_LOAD FLAGS(4);
    rw PT_LOAD FLAGS(6);
    init PT_LOAD FLAGS(5);
}
SECTIONS {
    . = KERNEL;
    kernel_base = .;
    .text : {
        KEEP(*(.boot))
        *(.text .text.*)
    } :text
    . = ALIGN(4096);
    text_end = .;
    .rodata : { *(.rodata .rodata.*) } :ro
    . = ALIGN(4096);
    ro_end = .;
    .data : { *(.data .data.* .got .got.*) } :rw
    .bss (NOLOAD) : ALIGN(16) {
        bss_begin = .;
        *(.bss .bss.* COMMON)
        . = ALIGN(4096);
        tables = .;
        . += 12 * 4096;
        stack_guard = .;
        . += 4096;
        . += 256 * 1024;
        stack_top = .;
    } :rw
    ASSERT(stack_top <= ((KERNEL & ~0x1fffff) + 0x200000), "kernel overflows L3 table")
    . = USER_IMAGE;
    .init_task : ALIGN(4096) { KEEP(*(.user)) } :init
    ASSERT(SIZEOF(.init_task) > 0 && (SIZEOF(.init_task) <= 4096 || SIZEOF(.init_task) == 0x68000 || SIZEOF(.init_task) == 0x168000), "invalid task layout")
    user_stack = USER_IMAGE + 0x70000;
    worker_stack = USER_IMAGE + 0x170000;
    window_frame = USER_IMAGE + 0x80000;
    /DISCARD/ : { *(.eh_frame* .comment .note* .llvm_addrsig .ARM.attributes) }
}
