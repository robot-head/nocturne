// Test-only stand-ins. --m1n1 uses the upstream headers for both
// compilation units, including the actual boot_args layout.
#pragma once
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>

#define MAX_CPUS 32
typedef uint64_t generic_func(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);
struct vector_args {
    generic_func *entry;
    uint64_t args[5];
    bool restore_logo;
};
struct boot_args {
    uint64_t phys_base, mem_size, top_of_kernel_data;
    struct { uint64_t base, stride, height; } video;
    uint32_t devtree_size;
};

extern int boot_cpu_idx;
extern uint64_t boot_args_addr;
extern struct boot_args cur_boot_args;
extern struct vector_args next_stage;
extern void *adt;
int adt_check_header(const void *);
int adt_path_offset(const void *, const char *);
int adt_path_offset_trace(const void *, const char *, int *);
bool adt_is_compatible(const void *, int, const char *);
int adt_get_reg(const void *, int *, const char *, int, uint64_t *, uint64_t *);
int adt_get_property_count(const void *, int);
int adt_first_property_offset(const void *, int);
int adt_next_property_offset(const void *, int);
const void *adt_getprop(const void *, int, const char *, uint32_t *);
const void *adt_getprop_by_offset(const void *, int, const char **, uint32_t *);
void *heapblock_alloc(size_t);
bool smp_is_alive(int);
uint64_t smp_get_mpidr(int);
uint64_t smp_get_release_addr(int);
void smp_set_wfe_mode(bool);
void dc_cvac_range(void *, size_t);
void ic_ivau_range(void *, size_t);
