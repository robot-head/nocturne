// Small stand-in for a vendor PHY. The only hardware-like state visible to
// this provider is a 16-byte status register block in the user donation.
#include <stdint.h>
#include <stddef.h>

#define BAR ((volatile unsigned char *)0x480000)
static int active;
static int mapped;

int vendor_phy_open(uint32_t port) {
    if (active || port > 6) return -1;
    return active = 1 + (int)port;
}
uintptr_t vendor_phy_map(int h, size_t bytes) {
    if (h != active || !h || mapped || bytes != 16 || h == 6) return UINTPTR_MAX;
    mapped = 1;
    return (uintptr_t)BAR;
}
int vendor_phy_poll_link(int h) {
    if (!mapped || h != active || h == 5) return -1;
#ifdef BAD_DRIVER
    // A present translation belonging to the other domain on PMP/PKRU.
    // No exception handler is registered in the driver capsule.
    return *(volatile unsigned char *)0x481000;
#else
    const unsigned char report[16] = {
        'P','H','Y','1', 1,1,1,0, 0xe8,3,0,0, 0,0,0,0
    };
    for (int i = 0; i < 16; i++) BAR[i] = report[i];
    if (h == 2) BAR[7] = 1;     // reserved
    if (h == 3) BAR[5] = 2;     // invalid link bit
    if (h == 4) BAR[12] = 1;    // PHY fault
    if (h == 7) BAR[6] = 0;     // incompatible duplex
    return 0;
#endif
}
int vendor_phy_unmap(uintptr_t addr, size_t bytes) {
    if (!mapped || addr != (uintptr_t)BAR || bytes != 16) return -1;
    mapped = 0;
    return 0;
}
int vendor_phy_close(int h) {
    if (h != active || !h || mapped) return -1;
    active = 0;
    return 0;
}
