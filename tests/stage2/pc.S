// Direct long-mode Linux entry. The test places a guest physical
// address at offset 64 of the kernel payload.
.text
.globl _start
_start:
    .org 64
address: .quad 0
    .org 512
    cmp $0x90000,%esi
    jne bad
    mov $1,%eax
    cpuid
    test $(1<<5),%ecx           // no nested VMX
    jnz bad
    mov $0x1f7,%dx              // no access to the monitor's ATA device
    inb %dx,%al
    test %al,%al
    jnz bad
    mov $'P',%al
    call put
    mov address(%rip),%rax
    // Make the guest's own page tables cover one extra 2 MiB page.
    // Now only the second-stage walk can reject that address.
    movq $0x4000083,0x12100
    mov (%rax),%bl
    mov $'K',%al
    call put
    cli
    hlt
bad:
    vmcall
put:
    mov %al,%cl
    mov $0x3fd,%dx
1:  inb %dx,%al
    test $0x20,%al
    jz 1b
    mov $0x3f8,%dx
    mov %cl,%al
    outb %al,%dx
    ret
