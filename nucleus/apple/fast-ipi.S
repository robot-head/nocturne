// Apple fast IPIs. IACK is neither read nor written for FIQ sources.
.text
.p2align 2
.global nocturne_notify
nocturne_notify:
    cmp x0, #1
    b.ne 1f
    msr S3_5_C15_C0_0, x1     // IMP_APL_IPI_RR_LOCAL_EL1
    isb
    ret
1:  msr S3_5_C15_C0_1, x1     // IMP_APL_IPI_RR_GLOBAL_EL1
    isb
    ret

.global nocturne_claim
nocturne_claim:
    mrs x0, S3_5_C15_C1_1     // IMP_APL_IPI_SR_EL1
    and x0, x0, #1
    cbz x0, 1f
    msr S3_5_C15_C1_1, x0     // W1C before inspecting the mailbox
    isb
1:  ret

.global nocturne_finish
nocturne_finish:
    ret
