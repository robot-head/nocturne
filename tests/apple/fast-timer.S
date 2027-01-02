// Only the m1n1 raw-image test. QEMU virt delivers PPI 30 as a FIQ.
.text
.global nocturne_claim
nocturne_claim:
    mrs x0, ICC_IAR0_EL1
    cmp x0, #30
    b.ne nocturne_bad_fiq
    isb
    ret
.global nocturne_finish
nocturne_finish:
    dsb sy
    msr ICC_EOIR0_EL1, x0
    isb
    ret
