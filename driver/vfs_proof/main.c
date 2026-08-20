/* Bounded FuseX/hardware proof for RMDIR. */

#include <stdint.h>
#include <stdio.h>

#include "spxf.h"
#include "spxn.h"
#include "spxn_rom.h"

static const char directory_path[] = "/vfs-dir";

static uint8_t check(uint8_t ok, const char *label)
{
    printf("%s %s\n", ok ? "OK" : "FAIL", label);
    return ok;
}

static void cleanup(void)
{
    spxf_close_all();
    (void)spxf_rmdir(directory_path);
}

int main(void)
{
    int16_t dir;
    uint8_t ok = 1u;

    printf("SPXVFS PROOF\n");
    ok &= check(spxn_rom_detect() == 1, "DETECT");
    ok &= check(spxf_select_slot(0) == SPXN_OK, "SELECT S0");
    cleanup();

    if (ok) ok &= check(spxf_mkdir(directory_path) == SPXN_OK, "MKDIR");
    if (ok) ok &= check(spxf_rmdir(directory_path) == SPXN_OK, "RMDIR");
    dir = ok ? spxf_opendir(directory_path) : SPXN_EROM;
    if (dir >= 0) (void)spxf_closedir((uint8_t)dir);
    ok &= check(dir == SPXN_EROM, "VERIFY GONE");

    if (!ok) cleanup();
    (void)spxf_select_slot(0);
    if (ok) printf("PASS\n");
    else printf("FAIL ROM %u\n", (unsigned)spxn_rom_error());
    return ok ? 0 : 1;
}
