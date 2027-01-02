// BOOTX64.EFI runs directly under UEFI. This loader has no OS runtime,
// network protocol, filesystem writes or firmware dependency after exit.
#include "efi.h"

static const Guid loaded_id = {0x5b1b31a1, 0x9562, 0x11d2, {0x8e,0x3f,0,0xa0,0xc9,0x69,0x72,0x3b}};
static const Guid simple_fs = {0x964e5b22, 0x6459, 0x11d2, {0x8e,0x39,0,0xa0,0xc9,0x69,0x72,0x3b}};
static const Guid acpi_id = {0x8868e871, 0xe4f1, 0x11d3, {0xbc,0x22,0,0x80,0xc7,0x3c,0x88,0x81}};
static const uint64_t load_error = (1ULL << 63) | 1;
static const uint64_t invalid_key = (1ULL << 63) | 2;
enum { BASE = 0x100000, PAGES = 1536, MAP_PAGES = 64, PAGE = 4096 };

typedef void (__attribute__((sysv_abi, noreturn)) *Entry)(void *, size_t, size_t, void *);

_Static_assert(IMAGE_BYTES == 0x540000, "paired board layout");
_Static_assert(ENTRY >= BASE && ENTRY < BASE+0x100000, "entry outside nucleus");

static void *acpi_root(struct system_table *st) {
    for (size_t i = 0; i < st->count; ++i) {
        const Guid *id = &st->config[i].id;
        if (id->a != acpi_id.a || id->b != acpi_id.b || id->c != acpi_id.c) continue;
        size_t j = 0;
        while (j < 8 && id->d[j] == acpi_id.d[j]) ++j;
        if (j == 8) return st->config[i].address;
    }
    return NULL;
}

// Open the payload on the loader's own volume. Check the exact extent
// including EOF. CRC32 detects a damaged or mismatched copy, not its origin.
static int load(struct services *bs, void *handle) {
    void *device = NULL, *protocol = NULL;
    if (bs->protocol(handle, &loaded_id, &device) || !device) return 0;
    if (bs->protocol(((struct loaded_image *)device)->device, &simple_fs, &protocol)
        || !protocol) return 0;
    struct filesystem *fs = protocol;
    struct file *root = NULL, *file = NULL;
    if (fs->root(fs, &root) || !root) return 0;
    Status err = root->open(root, &file, u"\\EFI\\NOCTURNE\\NOCTURNE.BIN", 1, 0);
    root->close(root);
    if (err || !file) return 0;
    bs->fill((void *)BASE, PAGES*PAGE, 0);
    size_t length = IMAGE_BYTES, tail = 1;
    uint8_t extra;
    int ok = !file->read(file, &length, (void *)BASE) && length == IMAGE_BYTES
        && !file->read(file, &tail, &extra) && !tail;
    file->close(file);
    uint32_t crc = 0;
    return ok && !bs->crc32((void *)BASE, length, &crc) && crc == IMAGE_CRC;
}

Status efi_main(void *handle, struct system_table *st) {
    if (!st || st->signature != 0x5453595320494249ULL || !st->boot) return load_error;
    struct services *bs = st->boot;
    struct text *out = st->output;
    void *rsdp = acpi_root(st);
    if (!rsdp || bs->watchdog(0, 0, 0, NULL)) {
        out->print(out, u"Nocturne: ACPI 2.0 and firmware watchdog required\r\n");
        return load_error;
    }
    // AllocateAddress / EfiLoaderCode. Never overwrite a firmware-owned
    // page when the fixed physical window is unavailable.
    uint64_t base = BASE, map = 0;
    if (bs->allocate(2, 1, PAGES, &base)) {
        out->print(out, u"Nocturne: board memory unavailable\r\n");
        return load_error;
    }
    if (!load(bs, handle)) {
        bs->release(base, PAGES);
        out->print(out, u"Nocturne: board image rejected\r\n");
        return load_error;
    }
    if (bs->allocate(0, 2, MAP_PAGES, &map)) {
        bs->release(base, PAGES);
        return load_error;
    }
    out->print(out, u"Nocturne: UEFI image loaded\r\n");
    // Only GetMemoryMap and ExitBootServices may be retried after a
    // firmware exit attempt. No logging or allocation between the calls.
    for (unsigned attempt = 0; attempt < 4; ++attempt) {
        size_t bytes = MAP_PAGES*PAGE, key = 0, stride = 0;
        uint32_t version = 0;
        if (bs->map(&bytes, (void *)map, &key, &stride, &version)
            || version != 1 || stride < 40 || stride > 256 || stride % 8
            || !bytes || bytes % stride || bytes / stride > 1024) break;
        Status err = bs->exit_boot(handle, key);
        if (err == invalid_key) continue;
        if (err) break;
        __asm__ volatile ("cli; cld" ::: "memory");
        ((Entry)ENTRY)((void *)map, bytes, stride, rsdp);
    }
    // Boot services might be partly dismantled. Do not return to them.
    for (;;) __asm__ volatile ("cli; hlt" ::: "memory");
}
