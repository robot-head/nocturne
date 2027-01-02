// The client and service use different values. Verify initial state,
// both halves of a vector, the last SIMD register, and rounding mode
// after several preemptions, calls and fault upcalls.
#if defined(DISPLAY_PROBE) || defined(REFLECT_PROBE)
.text
#ifdef __aarch64__
.arch armv8-a+simd
.globl vector_read
vector_read:
    umov x1, v0.d[0]
    umov x2, v0.d[1]
    umov x3, v31.d[1]
    mrs x4, fpcr
    mrs x5, fpsr
    cmp x1, x0
    b.ne 1f
    cmp x2, x0, lsl #4
    b.ne 1f
    cmp x3, x0
    b.ne 1f
    cmp x4, x0, lsl #22
    b.ne 1f
    cmp x5, x0
    b.ne 1f
    mov x0, #1
    ret
1:
    mov x0, #0
    ret
.globl vector_write
vector_write:
    lsl x1, x0, #4
    ins v0.d[0], x0
    ins v0.d[1], x1
    ins v31.d[1], x0
    lsl x1, x0, #22
    msr fpcr, x1
    msr fpsr, x0
    ret
#elif defined(__x86_64__)
.globl vector_read
vector_read:
    movq %xmm0, %rax
    cmpq %rdi, %rax
    jne 1f
    movhlps %xmm0, %xmm1
    movq %xmm1, %rax
    movq %rdi, %rcx
    shlq $4, %rcx
    cmpq %rcx, %rax
    jne 1f
    movq %xmm15, %rax
    cmpq %rdi, %rax
    jne 1f
    stmxcsr -8(%rsp)
    movl %edi, %ecx
    shll $13, %ecx
    orl $0x1f80, %ecx
    cmpl %ecx, -8(%rsp)
    jne 1f
    fnstcw -8(%rsp)
    shll $10, %edi
    orl $0x037f, %edi
    cmpw %di, -8(%rsp)
    jne 1f
    movl $1, %eax
    ret
1:
    xorl %eax, %eax
    ret
.globl vector_write
vector_write:
    movq %rdi, %xmm0
    movq %rdi, %xmm15
    movq %rdi, %rcx
    shlq $4, %rcx
    movq %rcx, %xmm1
    punpcklqdq %xmm1, %xmm0
    movl %edi, %ecx
    shll $13, %ecx
    orl $0x1f80, %ecx
    movl %ecx, -8(%rsp)
    ldmxcsr -8(%rsp)
    shll $10, %edi
    orl $0x037f, %edi
    movl %edi, -8(%rsp)
    fldcw -8(%rsp)
    ret
#elif defined(__riscv) && defined(REFLECT_PROBE)
.globl vector_write
vector_write:
    fmv.d.x f0, a0
    neg t0, a0
    fmv.d.x f31, t0
    slli t0, a0, 5
    or t0, t0, a0
    fscsr t0
    ret
.globl vector_read
vector_read:
    fmv.x.d t0, f0
    bne t0, a0, 1f
    fmv.x.d t0, f31
    neg t1, a0
    bne t0, t1, 1f
    frcsr t0
    slli t1, a0, 5
    or t1, t1, a0
    bne t0, t1, 1f
    li a0, 1
    ret
1:  li a0, 0
    ret
#endif
#endif
