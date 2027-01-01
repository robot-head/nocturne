// Borrowed views for vesper.native.export-abi/2. No allocator or
// retained storage. Each header and its data must outlive the call.
#pragma once
#include <stdint.h>

struct allocation {
    uint64_t count, capacity;
    uintptr_t address;
};

struct slice {
    const struct allocation *owner;
    uint64_t start, count;
};

_Static_assert(sizeof(struct allocation) == 24 && sizeof(struct slice) == 24,
               "requires the 64-bit Vesper slice ABI");

#define VIEW(NAME, ARRAY) \
    const struct allocation NAME##_storage = { \
        sizeof(ARRAY)/sizeof(*(ARRAY)), sizeof(ARRAY)/sizeof(*(ARRAY)), (uintptr_t)(ARRAY) \
    }; \
    const struct slice NAME = { &NAME##_storage, 0, sizeof(ARRAY)/sizeof(*(ARRAY)) }
