/* Fixed board VMAs for a small static Linux executable. */
ENTRY(_start)
PHDRS {
    text PT_LOAD FILEHDR PHDRS FLAGS(5);
    ro PT_LOAD FLAGS(4);
    data PT_LOAD FLAGS(6);
    tls PT_TLS FLAGS(4);
    stack PT_GNU_STACK FLAGS(6);
}
SECTIONS {
    . = 0x400000 + SIZEOF_HEADERS;
    .init : { KEEP(*(.init)) } :text
    .text : { *(.text .text.*) . = ALIGN(4); } :text
    .fini : { KEEP(*(.fini)) . = ALIGN(4); } :text
    ASSERT(. <= 0x500000, "code exceeds the Linux task slot")
    . = 0x500000;
    .rodata : { *(.rodata .rodata.* .srodata .srodata.*) BYTE(0) } :ro
    ASSERT(. <= 0x520000, "read-only data exceeds the Linux task slot")
    . = 0x520000;
    .tdata : { *(.tdata .tdata.*) } :data :tls
    .tbss (NOLOAD) : { *(.tbss .tbss.*) } :data :tls
    .init_array : {
        __init_array_start = .;
        KEEP(*(SORT_BY_INIT_PRIORITY(.init_array.*))) KEEP(*(.init_array))
        __init_array_end = .;
    } :data
    .fini_array : {
        __fini_array_start = .;
        KEEP(*(SORT_BY_INIT_PRIORITY(.fini_array.*))) KEEP(*(.fini_array))
        __fini_array_end = .;
    } :data
    .data : {
        *(.data .data.* .got .got.*)
        PROVIDE(__global_pointer$ = . + 0x800);
        *(.sdata .sdata.*)
        BYTE(0)
    } :data
    .bss (NOLOAD) : { *(.bss .bss.* .sbss .sbss.* COMMON) } :data
    ASSERT(. <= 0x540000, "private data exceeds the Linux task slot")
    /DISCARD/ : { *(.eh_frame* .comment .note* .llvm_addrsig .ARM.attributes .riscv.attributes) }
}
