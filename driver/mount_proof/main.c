/* Hardware/FuseX proof for the optional mount-management surface. */

#include <stdint.h>
#include <stdio.h>

#include "spxf.h"
#include "spxmount.h"
#include "spxn.h"

static const char empty[] = "";
static const struct spxmount_spec remote = {
    "https", "spectranext.net", "/test/https", empty, empty
};
static uint8_t bytes[16];
static char name[256];

static uint8_t check(uint8_t ok, const char *label)
{
    printf("%s %s\n", ok ? "OK" : "FAIL", label);
    return ok;
}

int main(void)
{
    int16_t fd;
    int16_t dir;
    int16_t count;
    uint8_t ok = 1u;

    printf("SPXMOUNT PROOF\n");
    ok &= check(spxn_detect() == 1, "DETECT");

    /* Slot 3 is application-owned. Clear a stale binding, but never alter
       slot 0: the proof must demonstrate coexistence with local XFS. */
    (void)spxmount_unmount(3);
    ok &= check(spxmount_mount(3, &remote) == SPXN_OK, "HTTPS MOUNT S3");
    ok &= check(spxf_select_slot(3) == SPXN_OK, "SELECT S3");

    fd = spxf_open("folder/file-d.bin", SPXF_RDONLY, 0);
    ok &= check(fd >= 0, "REMOTE OPEN");
    if (fd >= 0) {
        count = spxf_read((uint8_t)fd, bytes, sizeof bytes);
        ok &= check(count > 0, "REMOTE READ");
        ok &= check(spxf_close((uint8_t)fd) == SPXN_OK, "REMOTE CLOSE");
    }

    ok &= check(spxf_select_slot(0) == SPXN_OK, "SELECT S0");
    dir = spxf_opendir("/");
    ok &= check(dir >= 0, "LOCAL XFS");
    if (dir >= 0) {
        count = spxf_readdir((uint8_t)dir, name);
        ok &= check(count == SPXN_OK || count == SPXF_EOF, "LOCAL READDIR");
        ok &= check(spxf_closedir((uint8_t)dir) == SPXN_OK, "LOCAL CLOSE");
    }

    ok &= check(spxmount_unmount(3) == SPXN_OK, "UNMOUNT S3");
    (void)spxf_select_slot(0);
    if (ok) printf("PASS\n");
    else printf("FAIL ROM %u\n", (unsigned)spxn_rom_error());
    return ok ? 0 : 1;
}
