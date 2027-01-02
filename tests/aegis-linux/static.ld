/* GNU-style static ELF with separate header and RELRO loads. */
ENTRY(_start)
PHDRS {
    header PT_LOAD FILEHDR PHDRS FLAGS(4);
    text PT_LOAD FLAGS(5);
    ro PT_LOAD FLAGS(4);
    data PT_LOAD FLAGS(6);
    sealed PT_GNU_RELRO FLAGS(4);
    stack PT_GNU_STACK FLAGS(6);
}
SECTIONS {
    . = origin + SIZEOF_HEADERS;
    .header : { BYTE(0) } :header
    . = ALIGN(16384);
    .text : { *(.text .text.*) . = ALIGN(4); } :text
    . = ALIGN(16384);
    .rodata : { *(.rodata .rodata.* .srodata .srodata.*) BYTE(0) } :ro
    . = ALIGN(16384);
    .data.rel.ro : {
        *(.data.rel.ro .data.rel.ro.*)
        . = ALIGN(16384);
    } :data :sealed
    .data : {
        *(.data .data.* .got .got.* .sdata .sdata.*)
        BYTE(0)
    } :data
    .bss (NOLOAD) : { *(.bss .bss.* .sbss .sbss.* COMMON) } :data
    /DISCARD/ : { *(.eh_frame* .comment .note* .llvm_addrsig .ARM.attributes .riscv.attributes) }
}
