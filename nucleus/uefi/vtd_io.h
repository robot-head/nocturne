// Narrow register boundary for the q35 adapter. The register index
// is a bit position in the firmware-approved mask, never an ACPI pointer.
#pragma once
#include "vtd.h"

#define PCI_COMMAND (*(volatile uint16_t *)0x09001004UL)
#define MSIX_CONTROL (*(volatile uint16_t *)0x09001042UL)
#define MSIX(idx, word) (*(volatile uint32_t *)(0x09005000UL+(idx)*16+(word)*4))
#define PENDING (*(volatile uint32_t *)0x09007000UL)
#define LAPIC(off) (*(volatile uint32_t *)(0x09006000UL+(off)))

static inline uint32_t read32(unsigned slot, unsigned offset) {
    return *(volatile uint32_t *)(VTD_VA + 4096*slot + offset);
}

static inline uint64_t read64(unsigned slot, unsigned offset) {
    return *(volatile uint64_t *)(VTD_VA + 4096*slot + offset);
}

static inline void write32(unsigned slot, unsigned offset, uint32_t value) {
    *(volatile uint32_t *)(VTD_VA + 4096*slot + offset) = value;
}

static inline void write64(unsigned slot, unsigned offset, uint64_t value) {
    *(volatile uint64_t *)(VTD_VA + 4096*slot + offset) = value;
}

static inline uint64_t apic_base(void) {
    uint32_t low, high;
    __asm__ volatile("rdmsr" : "=a"(low), "=d"(high) : "c"(0x1b));
    return ((uint64_t)high << 32) | low;
}

static inline uintptr_t physical(const volatile void *page) {
    return (uintptr_t)page;
}
