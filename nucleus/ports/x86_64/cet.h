// User-only Control-flow Enforcement Technology. The IDT and all
// supervisor returns stay on the ordinary, private kernel stack.
enable_cet:
    movq %cr4, %rax
    btrq $23, %rax
    jnc 1f
    movq %rax, %cr4
1:
#ifndef NOCTURNE_REFLECT
    // CR0.WP is already set. The reflected Linux peer multiplexes
    // several threads in one root and has no per-thread SSP contract.
    xorl %eax, %eax
    cpuid
    cmpl $7, %eax
    jb 2f
    movl $7, %eax
    xorl %ecx, %ecx
    cpuid
    testl $0x80, %ecx              // CET_SS
    jz 2f
    movl $1, %esi                  // SH_STK_EN, never WR_SHSTK_EN
#if !defined(CAPSULE_TEXT) || defined(NOCTURNE_BOCHS)
    // The built-in task has an ENDBR64 landing pad. The Bochs serial
    // client and worker use direct dispatch. Other user objects may
    // contain jump tables whose destinations have no landing pads.
    testl $0x100000, %edx          // CET_IBT
    jz 1f
    orl $4, %esi
1:
#endif
    movl $0x6a2, %ecx              // IA32_S_CET
    xorl %edx, %edx
    xorl %eax, %eax
    wrmsr
    movl $0x6a0, %ecx              // IA32_U_CET
    movl %esi, %eax
    wrmsr
    rdmsr
    cmpl %esi, %eax
    jne stop_bad_mapping
    movq %cr4, %rax
    btsq $23, %rax
    movq %rax, %cr4
2:
    ret

// Hardware loads PL3_SSP on IRETQ and saves it before dispatching
// the IDT gate. The validated root selects the private supervisor
// copy. Both tasks use the same linear addresses in separate frames.
restore_ssp:
    movq %cr4, %rax
    testl $0x800000, %eax
    jz 2f
    task_offset
    shrq $(ROOT_SHIFT - 2), %rax
    movl task_ssp(%rax), %eax
    movl $0x6a7, %ecx
    xorl %edx, %edx
    wrmsr
2:  ret

save_ssp:
    movq %cr4, %rax
    testl $0x800000, %eax
    jz 2f
    task_offset
    shrq $(ROOT_SHIFT - 2), %rax
    movq %rax, %rsi
    movl $0x6a7, %ecx
    rdmsr
    testl %edx, %edx
    jnz stop_bad_mapping
    testl $7, %eax
    jnz stop_bad_mapping
    cmpl $0x584000, %eax
    jb stop_bad_mapping
    cmpl $0x594000, %eax
    ja stop_bad_mapping
    movl %eax, task_ssp(%rsi)
2:  ret

.pushsection .data,"aw"
.balign 8
task_ssp: .long 0x594000, 0x594000
.popsection
#else
    ret
#endif
