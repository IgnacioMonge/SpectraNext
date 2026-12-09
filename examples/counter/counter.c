/* Count how many times this program has run. The count lives in the
   cartridge's local flash filesystem (XFS) and survives power-off. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "spxf.h"
#include "spxmount.h"
#include "spxn.h"

#define SLOT 0u  /* local XFS at boot; HTTP(S) and TNFS slots are not for saves */

static const char file[] = "/counter.dat";
static const char temp[] = "/counter.tmp";
static char uri[SPXMOUNT_URI_MAX];

static int fail(const char *step, int16_t error)
{
    printf("%s failed: %d (ROM $%02X)\n", step, error, spxn_rom_error());
    spxf_close_all();
    return 1;
}

int main(void)
{
    uint16_t count = 0;
    int16_t fd;
    int16_t result;

    if (spxn_detect() != 1) {
        puts("Spectranext cartridge required");
        return 1;
    }
    /* Write only where the user expects saves: local XFS. */
    if (spxmount_info(SLOT, uri) != SPXN_OK || strncmp(uri, "xfs://", 6) != 0) {
        puts("Slot 0 is not local XFS");
        return 1;
    }
    result = spxf_select_slot(SLOT);
    if (result < 0) return fail("Select slot", result);

    fd = spxf_open(file, SPXF_RDONLY, 0u);
    if (fd >= 0) {
        result = spxf_read((uint8_t)fd, &count, sizeof count);
        spxf_close((uint8_t)fd);
        if (result != (int16_t)sizeof count) return fail("Read", result);
    } else if (fd != SPXN_EROM || spxn_rom_error() != SPXN_ROM_ENOENT) {
        /* Only "no such file" means first run; anything else is an error. */
        return fail("Open", fd);
    }

    ++count;
    /* Write a temporary copy, commit it to flash, verify it, then rename it
       over the old file. A failure leaves the previous count in place. */
    result = spxf_replace_atomic(file, temp, &count, sizeof count);
    if (result < 0) return fail("Save", result);

    printf("This program has run %u time%s\n", count, count == 1u ? "" : "s");
    spxf_close_all();  /* returning to BASIC does not close handles */
    return 0;
}
