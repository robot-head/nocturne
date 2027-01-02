// T8132 permission remapping. Only the opt-in raw payload links this
// unit. The permanent kernel mappings are identical in both TTBR roots.
// The handoff runs unguarded, with DAIF masked and translation off.
#ifdef NOCTURNE_M4_VIRT
// The same initialization and readback paths run with these five
// register slots on QEMU. Early code still executes at its load address.
.data
.balign 8
.global nocturne_sprr_fixture
nocturne_sprr_fixture:
    .quad 0x610f0520, 0, 0, 0, 0
#define CPU_ID 0
#define GXF 8
#define CONFIG 16
#define SUPERVISOR 24
#define USER_MASK 32
#define READ_REG(dst, name) adr x17, nocturne_sprr_fixture ; ldr dst, [x17, name]
#define WRITE_REG(name, src) adr x17, nocturne_sprr_fixture ; str src, [x17, name]
#else
#define CPU_ID midr_el1
#define GXF S3_6_C15_C1_2
#define CONFIG S3_6_C15_C1_0
#define SUPERVISOR S3_6_C15_C1_6
#define USER_MASK S3_6_C15_C1_5
#define READ_REG(dst, name) mrs dst, name
#define WRITE_REG(name, src) msr name, src
#endif

.text
.p2align 4
.macro kernel_permissions reg
    // Index 3 RW for data and devices, 10 RX for text, 11 R for constants.
    mov \reg, #0x3000
    movk \reg, #0x2100, lsl #32
.endm

.global nocturne_sprr_init
nocturne_sprr_init:
    READ_REG(x9, CPU_ID)
    ubfx x10, x9, #24, #8
    cmp x10, #0x61
    b.ne .Lrefuse
    ubfx x10, x9, #4, #12
    cmp x10, #0x52              // T8132 E core
    b.eq 1f
    cmp x10, #0x53              // T8132 P core
    b.ne .Lrefuse
1:
    READ_REG(x9, GXF)       // GXF_CONFIG_EL1
    tbnz x9, #0, .Lrefuse
    READ_REG(x9, CONFIG)       // SPRR_CONFIG_EL1
    cbnz x9, .Lrefuse           // never overwrite a firmware-owned policy
    mov x9, #1
    WRITE_REG(CONFIG, x9)
    isb
    WRITE_REG(USER_MASK, xzr)      // EL0 starts with no access
    isb
    kernel_permissions x9
    WRITE_REG(SUPERVISOR, x9)
    isb
    READ_REG(x10, USER_MASK)
    cbnz x10, .Lrefuse
    READ_REG(x10, SUPERVISOR)
    cmp x9, x10
    b.ne .Lrefuse
    READ_REG(x9, CONFIG)
    cmp x9, #1
    b.ne .Lrefuse
    mov x0, #1
    ret
.Lrefuse:
    mov x0, #0
    ret

.global nocturne_sprr_read
nocturne_sprr_read:
    READ_REG(x9, CONFIG)
    cmp x9, #1
    b.ne stop_bad_mapping
    kernel_permissions x9
    READ_REG(x10, SUPERVISOR)
    cmp x9, x10
    b.ne stop_bad_mapping
    READ_REG(x0, USER_MASK)
    ret

.global nocturne_sprr_write
nocturne_sprr_write:
    dsb ish
#ifdef NOCTURNE_M4_VIRT
    // QEMU has no Apple registers. Check every proposed EL0 grant
    // against the active translation root and the live window descriptor.
    // Client and worker private pages have identical permission indices.
    cbz x0, .Lrecord
    mov x10, #0x30000000
    movk x10, #0x2010, lsl #48
    mrs x11, ttbr0_el1
    and x11, x11, #0xffffffffffff
    ldr x12, =m4_tables_pa
    ldr x12, [x12]
    sub x11, x11, x12
    cbz x11, 1f
    cmp x11, #32, lsl #12      // worker TTBR0
    b.ne stop_bad_mapping
    b 2f
1:
    ldr x12, =tables
    add x12, x12, #24, lsl #12 // client L3
    ldr x12, [x12, #(352 * 8)]
    cbz x12, 2f
    ldr x13, =m4_donation
    ldr x13, [x13]
    lsl x13, x13, #12
    orr x13, x13, #(1 << 54)
    mov x14, #0x0f43
    orr x13, x13, x14
    cmp x12, x13
    b.ne stop_bad_mapping
    orr x10, x10, #0x03000000
2:
    cmp x0, x10
    b.ne stop_bad_mapping
.Lrecord:
#endif
    WRITE_REG(USER_MASK, x0)
    isb
    ret
.ltorg
