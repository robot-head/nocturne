// Stable, little-endian physical record. Only extent_bytes bytes are live.
// Extent kinds are defined by @nocturne/boot-extents. Keep allocation in
// stage 1 until nocturne_m1n1_prepare has sealed the record.
#pragma once
#include <stdint.h>
#include <stddef.h>

#define NOCTURNE_M4_MAGIC UINT64_C(0x314d344d54434f4e) /* NOCTM4M1 */
#define NOCTURNE_M4_CPUS 32
#define NOCTURNE_M4_BYTES (1024 * 24)

struct nocturne_window {
    uint64_t base, size;
};

struct nocturne_cpu {
    uint64_t mpidr, release;
};

struct nocturne_handoff {
    uint64_t magic, extent_bytes, image, image_size;
    struct nocturne_window aic, uart;
    uint64_t iack_offset, boot_mpidr, parked;
    struct nocturne_cpu cpu[NOCTURNE_M4_CPUS];
    uint8_t extents[NOCTURNE_M4_BYTES];
};

_Static_assert(offsetof(struct nocturne_handoff, extents) == 600, "m1n1 handoff layout");

// The caller has already loaded the raw AArch64 image in private heap
// memory at a 16 KiB boundary and started the secondary cores. On success
// m1n1's normal shutdown path vectors to entry with x0=record, x1=size.
int nocturne_m1n1_prepare(uint64_t image, uint64_t length, uint64_t entry);
