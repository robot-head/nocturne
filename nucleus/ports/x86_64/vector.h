// Long mode has OSFXSR enabled, OSXSAVE disabled. The two user roots
// have disjoint aligned x87, MMX, MXCSR and XMM0-15 images. Never infer
// their identity from a user register.
.macro vector_context
    movq %cr3, %rax
    andq $-4096, %rax
    subq $(tables + ROOT_OFFSET), %rax
    jz 1f
    cmpq $(1 << ROOT_SHIFT), %rax
    jne stop_bad_mapping
1:
    shrq $(ROOT_SHIFT - 9), %rax
.endm

.pushsection .data,"aw"
.balign 16
user_vectors:
.rept 2
    .short 0x037f
    .zero 22
    .long 0x1f80
    .zero 484
.endr
.popsection
.pushsection .bss,"aw",@nobits
.balign 16
kernel_vectors: .space 512
.popsection
