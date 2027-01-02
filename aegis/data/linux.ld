/* Static Linux task in the fixed board slot. The file header and program
   headers are visible through AT_PHDR. All three protection boundaries
   are aligned for both board page sizes. */
ENTRY(_start)
PHDRS {
    text PT_LOAD FILEHDR PHDRS FLAGS(5);
    ro PT_LOAD FLAGS(4);
    data PT_LOAD FLAGS(6);
    stack PT_GNU_STACK FLAGS(6);
}
SECTIONS {
    . = 0x400000 + SIZEOF_HEADERS;
    .text : { *(.text .text.*) . = ALIGN(4); } :text
    ASSERT(. <= 0x500000, "code exceeds the Linux task slot")
    . = 0x500000;
    .rodata : { *(.rodata .rodata.* .srodata .srodata.*) BYTE(0) } :ro
    ASSERT(. <= 0x520000, "read-only data exceeds the Linux task slot")
    . = 0x520000;
    .data : {
        *(.data .data.* .sdata .sdata.* .got .got.*)
        BYTE(0)
    } :data
    .bss (NOLOAD) : { *(.bss .bss.* .sbss .sbss.* COMMON) } :data
    ASSERT(. <= 0x540000, "private data exceeds the Linux task slot")
    /DISCARD/ : { *(.eh_frame* .comment .note* .llvm_addrsig .ARM.attributes .riscv.attributes) }
}
