ENTRY(_start)
PHDRS {
    text PT_LOAD FLAGS(5);
    ro PT_LOAD FLAGS(4);
    data PT_LOAD FLAGS(6);
}
SECTIONS {
    . = 0x400000;
    .text : { KEEP(*(.entry)) *(.text .text.*) } :text
    ASSERT(SIZEOF(.text) <= 0x100000, "capsule code is too large")
    . = 0x500000;
    .rodata : { *(.rodata .rodata.* .srodata .srodata.* .got .got.*) } :ro
    ASSERT(SIZEOF(.rodata) <= 0x20000, "capsule rodata is too large")
    . = 0x520000;
    .data : { BYTE(0) *(.data .data.* .sdata .sdata.*) } :data
    .bss (NOLOAD) : { *(.bss .bss.* .sbss .sbss.* COMMON) } :data
    ASSERT(. <= 0x540000, "capsule data is too large")
    /DISCARD/ : { *(.eh_frame* .comment .note* .llvm_addrsig .ARM.attributes .riscv.attributes) }
}
