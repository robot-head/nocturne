// QEMU-only experiment. Each boot gets a private copy of the OVMF
// variable store. Publish the stable option before the one-shot trial.
#include "slots.h"

static const Guid global = {0x8be4df61, 0x93ca, 0x11d2, {0xaa,0x0d,0,0xe0,0x98,3,0x2b,0x8c}};
static const Guid loaded = {0x5b1b31a1, 0x9562, 0x11d2, {0x8e,0x3f,0,0xa0,0xc9,0x69,0x72,0x3b}};
static const Guid paths = {0x9576e91, 0x6d3f, 0x11d2, {0x8e,0x39,0,0xa0,0xc9,0x69,0x72,0x3b}};
static const Status missing = (1ULL << 63) | 14;
static const Status failed = (1ULL << 63) | 1;
enum { STABLE = 0x7a50, TRIAL = 0x7a51, MAX_PATH = 512, FLAGS = 7 };

_Static_assert(STABLE_GEN > 0 && STABLE_GEN <= 4096 && TRIAL_GEN > 0
               && TRIAL_GEN <= 4096 && STABLE_GEN != TRIAL_GEN, "invalid slot selection");

static int absent(struct runtime *rt, const uint16_t *name) {
    size_t length = 0;
    return rt->get(name, &global, NULL, &length, NULL) == missing;
}

// Copy one device path, without its end node. Do not accept multiple
// instances or a path lacking the GPT partition node.
static size_t volume(const uint8_t *path) {
    size_t n = 0;
    int disk = 0;
    while (n+4 <= MAX_PATH) {
        const uint8_t *node = path+n;
        size_t size = node[2] | (node[3]<<8);
        if (size < 4 || size > MAX_PATH-n) return 0;
        if (node[0] == 0x7f)
            return node[1] == 0xff && size == 4 && disk ? n : 0;
        if (node[0] == 4 && node[1] == 1) {
            if (disk || size != 42 || node[40] != 2 || node[41] != 2) return 0;
            disk = 1;
        }
        n += size;
    }
    return 0;
}

struct option {
    uint32_t attributes;
    uint16_t bytes;
    uint16_t description[17];
    uint8_t path[MAX_PATH+4+SLOT_UNITS*2+4+sizeof(struct slot)];
};
_Static_assert(offsetof(struct option, path) == 40, "EFI_LOAD_OPTION layout");

static int install(struct runtime *rt, const uint8_t *device, size_t bytes, unsigned gen,
                   int trial) {
    static const uint16_t title[] = u"Nocturne gen0000";
    struct option record;
    uint16_t name[SLOT_UNITS];
    generation_path(name, gen, 1);
    record.attributes = 1; // LOAD_OPTION_ACTIVE
    record.bytes = bytes+4+sizeof(name)+4;
    for (unsigned i = 0; i < 17; ++i) record.description[i] = title[i];
    for (unsigned i = 0; i < 4; ++i) record.description[12+i] = name[18+i];
    uint8_t *p = record.path;
    for (unsigned i = 0; i < bytes; ++i) *p++ = device[i];
    *p++ = 4;
    *p++ = 4; // MEDIA_FILEPATH_DP
    *p++ = 4+sizeof(name);
    *p++ = 0;
    for (unsigned i = 0; i < SLOT_UNITS; ++i) {
        *p++ = name[i];
        *p++ = 0;
    }
    *p++ = 0x7f;
    *p++ = 0xff;
    *p++ = 4;
    *p++ = 0;
    const struct slot marker = {"NOCTAB01", gen, trial, {0}};
    for (size_t i = 0; i < sizeof(marker); ++i) *p++ = ((const uint8_t *)&marker)[i];
    size_t length = offsetof(struct option, path) + record.bytes + sizeof(marker);
    return !rt->set(trial ? u"Boot7A51" : u"Boot7A50", &global, FLAGS, length, &record);
}

Status efi_main(void *handle, struct system_table *st) {
    if (!st || st->signature != 0x5453595320494249ULL || !st->boot || !st->runtime
        || !virtual_slots()) return failed;
    struct runtime *rt = st->runtime;
    struct services *bs = st->boot;
    void *app = NULL, *device = NULL;
    if (bs->protocol(handle, &loaded, &app) || !app
        || bs->protocol(((struct loaded_image *)app)->device, &paths, &device)
        || !device) return failed;
    size_t n = volume(device);
    uint16_t order[129], next = TRIAL;
    uint32_t attrs = 0;
    size_t size = sizeof(order)-2;
    if (!n || rt->get(u"BootOrder", &global, &attrs, &size, order+1)
        || attrs != FLAGS || (size & 1) || size > sizeof(order)-2
        || !absent(rt, u"BootNext") || !absent(rt, u"Boot7A50") || !absent(rt, u"Boot7A51"))
        return failed;
    for (size_t i = 1; i <= size/2; ++i) {
        if (order[i] == STABLE || order[i] == TRIAL) return failed;
    }
    order[0] = STABLE;
    if (!install(rt, device, n, STABLE_GEN, 0)
        || rt->set(u"BootOrder", &global, FLAGS, size+2, order)
        || !install(rt, device, n, TRIAL_GEN, 1)
        || rt->set(u"BootNext", &global, FLAGS, sizeof(next), &next)) return failed;
    st->output->print(st->output, u"Nocturne: trial armed via BootNext\r\n");
    rt->reset(0, 0, 0, NULL);
    return failed;
}
