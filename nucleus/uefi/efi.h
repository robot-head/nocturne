// Minimal UEFI 2.x x64 ABI. Compiled for the firmware calling convention.
// Only the entries called by the loader are typed.
#pragma once
#include <stddef.h>
#include <stdint.h>

typedef uint64_t Status;
typedef struct {
    uint32_t a;
    uint16_t b, c;
    uint8_t d[8];
} Guid;

struct file {
    uint64_t revision;
    Status (*open)(struct file *, struct file **, const uint16_t *, uint64_t, uint64_t);
    Status (*close)(struct file *);
    void *remove;
    Status (*read)(struct file *, size_t *, void *);
};

struct filesystem {
    uint64_t revision;
    Status (*root)(struct filesystem *, struct file **);
};

struct loaded_image {
    uint32_t revision;
    void *parent, *system, *device;
};

struct text {
    void *reset;
    Status (*print)(struct text *, const uint16_t *);
};

struct services {
    uint8_t header[24];
    void *tpl[2];
    Status (*allocate)(uint32_t, uint32_t, size_t, uint64_t *);
    Status (*release)(uint64_t, size_t);
    Status (*map)(size_t *, void *, size_t *, size_t *, uint32_t *);
    void *pool_events_interfaces[11];
    Status (*protocol)(void *, const Guid *, void **);
    void *devices_images[9];
    Status (*exit_boot)(void *, size_t);
    void *monotonic, *stall;
    Status (*watchdog)(size_t, uint64_t, size_t, const uint16_t *);
    void *controllers_protocols[10];
    Status (*crc32)(const void *, size_t, uint32_t *);
    void *copy;
    void (*fill)(void *, size_t, uint8_t);
};

struct config_table {
    Guid id;
    void *address;
};

struct system_table {
    uint64_t signature;
    uint8_t header_rest[16];
    void *vendor;
    uint32_t revision;
    void *input_handle, *input, *output_handle;
    struct text *output;
    void *error_handle, *error, *runtime;
    struct services *boot;
    size_t count;
    struct config_table *config;
};

_Static_assert(sizeof(Guid) == 16 && sizeof(struct config_table) == 24, "EFI GUID");
_Static_assert(offsetof(struct system_table, boot) == 96, "EFI system table");
_Static_assert(offsetof(struct services, protocol) == 152, "HandleProtocol");
_Static_assert(offsetof(struct services, exit_boot) == 232, "ExitBootServices");
_Static_assert(offsetof(struct services, crc32) == 344, "CalculateCrc32");
_Static_assert(offsetof(struct loaded_image, device) == 24, "LoadedImage");
_Static_assert(offsetof(struct file, read) == 32, "File.Read");
