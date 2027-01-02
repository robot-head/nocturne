.section .boot,"ax"
.code32
.globl _start
_start:
    mov $0x10,%eax
    mov %eax,%ds
    mov %eax,%es
    mov %eax,%ss
    mov $0x1000000,%esp
    xor %eax,%eax
    mov $0x200000,%edi
    mov $3072,%ecx
    rep stosl
    movl $0x201003,0x200000
    movl $0x202003,0x201000
    mov $0x202000,%edi
    mov $0x83,%eax
    mov $512,%ecx
1:  stosl
    add $4,%edi
    add $0x200000,%eax
    loop 1b
    mov $0x200000,%eax
    mov %eax,%cr3
    mov $0x620,%eax
    mov %eax,%cr4
    mov $0xc0000080,%ecx
    rdmsr
    or $0x900,%eax
    wrmsr
    mov %cr0,%eax
    and $~0x6000000c,%eax
    or $0x80010023,%eax
    mov %eax,%cr0
    lgdt ptr
    ljmp $8,$long_mode
.code64
long_mode:
    mov $0x10,%eax
    mov %eax,%ss
    mov %eax,%ds
    mov %eax,%es
    xor %eax,%eax
    mov %eax,%fs
    mov %eax,%gs
    mov $0x18,%eax
    ltr %ax
    mov $0x3fb,%dx
    mov $3,%al
    outb %al,%dx
    lea bss_begin(%rip),%rdi
    lea bss_end(%rip),%rcx
    sub %rdi,%rcx
    xor %eax,%eax
    rep stosb
    // One Haswell PE. The next 32 MiB boundary starts the EPT donation.
    mov $1,%eax
    cpuid
    test $(1<<5),%ecx
    jz unsupported
    mov $0x3a,%ecx                // IA32_FEATURE_CONTROL
    rdmsr
    test $1,%al
    jnz 1f
    or $5,%al
    wrmsr
1:  test $4,%al
    jz unsupported
    mov $0x480,%ecx               // VMX_BASIC, true controls required
    rdmsr
    test $(1<<23),%edx
    jz unsupported
    and $0x7fffffff,%eax
    mov %eax,%r8d
    mov $0x48c,%ecx               // EPT_VPID_CAP
    rdmsr
    and $0x2114040,%eax           // 4-level, WB, 2M, INVEPT, single
    cmp $0x2114040,%eax
    jne unsupported
    and $0x201,%edx               // INVVPID, single context
    cmp $0x201,%edx
    jne unsupported
    mov %cr4,%rax
    or $0x2000,%eax
    mov %rax,%cr4
    mov $0x300000,%edi
    mov $(0x20000/8),%ecx
    xor %eax,%eax
    rep stosq
    mov %r8d,0x300000
    mov %r8d,0x301000
    vmxon vmxon_page(%rip)
    jna fail
    vmclear vmcs_page(%rip)
    jna fail
    vmptrld vmcs_page(%rip)
    jna fail
    lea banner(%rip),%rsi
    call puts
    mov $3,%edi
    mov $GUEST_MIB,%esi
    call vesper_hv_boot
    vmxoff
    jna fail
    test %rax,%rax
    jz retired
    cmp $1,%eax
    jne fail
    lea fault(%rip),%rsi
    jmp shutdown
retired:
    lea done(%rip),%rsi
    jmp shutdown

// The raw ATA file is private to the loader. No ATA port is set in
// the guest allowlist. Each command reads at most 128 LBA28 sectors.
read_disk:
    mov $0x3f6,%dx
    mov $2,%al                   // nIEN
    outb %al,%dx
1:  mov $128,%r10d
    cmp %r10d,%r9d
    cmovb %r9d,%r10d
    mov %r8d,%eax
    shr $24,%eax
    or $0xe0,%al
    mov $0x1f6,%dx
    outb %al,%dx
    mov $0x1f2,%dx
    mov %r10d,%eax
    outb %al,%dx
    mov %r8d,%eax
    inc %edx
    outb %al,%dx
    shr $8,%eax
    inc %edx
    outb %al,%dx
    shr $8,%eax
    inc %edx
    outb %al,%dx
    mov $0x1f7,%dx
    mov $0x20,%al
    outb %al,%dx
    sub %r10d,%r9d
    add %r10d,%r8d
2:  mov $1000000,%ecx
    mov $0x1f7,%dx
3:  inb %dx,%al
    test $0x80,%al
    jnz 4f
    test $0x21,%al
    jnz fail
    test $8,%al
    jnz 5f
4:  loop 3b
    jmp fail
5:  mov $256,%ecx
    mov $0x1f0,%dx
    rep insw
    dec %r10d
    jnz 2b
    test %r9d,%r9d
    jnz 1b
    ret

.globl prepare_linux
prepare_linux:
    mov $0x3000000,%edi
    xor %r8d,%r8d
    mov $KERNEL_SECTORS,%r9d
    call read_disk
    mov $(0x2000000+RAMDISK),%edi
    mov $KERNEL_SECTORS,%r8d
    mov $DISK_SECTORS,%r9d
    call read_disk
    lea params(%rip),%rsi
    mov $0x2090000,%edi
    mov $(params_end-params),%ecx
    rep movsb

    // Linux 64-bit protocol, flat selectors 0x10/0x18, identity CR3.
    movq $0x11003,0x2010000
    movq $0x12003,0x2011000
    mov $0x2012000,%edi
    mov $(GUEST_MIB/2),%ecx
    mov $0x83,%eax
1:  stosq
    add $0x200000,%eax
    loop 1b
    movabs $0x00af9b000000ffff,%rax
    mov %rax,0x2008010
    movabs $0x00cf93000000ffff,%rax
    mov %rax,0x2008018
    movabs $0x00008b0090000067,%rax
    mov %rax,0x2008020
    ret

.globl fail,unsupported
fail:
    lea broken(%rip),%rsi
    jmp shutdown
unsupported:
    lea missing(%rip),%rsi
shutdown:
    call puts
    mov $0x3fd,%dx
1:  inb %dx,%al
    test $0x40,%al
    jz 1b
    mov $0x8900,%dx
    lea power(%rip),%rsi
    mov $8,%ecx
    rep outsb
1:  hlt
    jmp 1b
puts:
    mov $0x3fb,%dx
    mov $3,%al
    outb %al,%dx
1:  mov $0x3fd,%dx
2:  inb %dx,%al
    test $0x20,%al
    jz 2b
    lodsb
    test %al,%al
    jz 3f
    mov $0x3f8,%dx
    outb %al,%dx
    jmp 1b
3:  ret

.balign 8
.globl gdt
gdt: .quad 0,0x00af9b000000ffff,0x00cf93000000ffff
    .quad 0x0000892030000067,0
ptr: .word 39
    .quad gdt
vmxon_page: .quad 0x300000
vmcs_page: .quad 0x301000
power: .ascii "Shutdown"
banner:  .asciz "Nocturne VMX EPT VPID\n"
done:    .asciz "\nNocturne stage2 retired\n"
fault:   .asciz "\nNocturne stage2 guest fault\n"
broken:  .asciz "\nNocturne stage2 monitor fault\n"
missing: .asciz "\nNocturne stage2 unsupported\n"

.section .rodata,"a"
params: .incbin PARAMS_FILE
params_end:
