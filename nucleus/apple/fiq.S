// EL1h and lower-EL FIQ vector tail. FIQ stays masked throughout.
// The leaf chain uses the general register PCS and no SIMD/SME.
#include "../ports/aarch64/exception.h"
.text
.p2align 4
.global nocturne_fiq
nocturne_fiq:
    exception_enter
    bl nocturne_handle_fiq
    exception_return
