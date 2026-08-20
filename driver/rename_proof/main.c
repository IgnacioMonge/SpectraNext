/* Bounded hardware proof for the public RENAME vector. */

#include <stdint.h>
#include <stdio.h>

#include "spxf.h"
#include "spxn.h"
#include "spxn_rom.h"

static const char source[] = "/rn-source";
static const char destination[] = "/rn-dest";
static const char payload[] = "RENAME";

static uint8_t check(uint8_t ok, const char *label)
{
    printf("%s %s\n", ok ? "OK" : "FAIL", label);
    return ok;
}

static void cleanup(void)
{
    spxf_close_all();
    (void)spxf_unlink(source);
    (void)spxf_unlink(destination);
}

static uint8_t path_exists(const char *path)
{
    int16_t fd = spxf_open(path, SPXF_RDONLY, 0);
    if (fd < 0) return 0u;
    (void)spxf_close((uint8_t)fd);
    return 1u;
}

int main(void)
{
    int16_t fd;
    uint8_t ok = 1u;

    printf("SPXRENAME PROOF\n");
    ok &= check(spxn_rom_detect() == 1, "DETECT");
    ok &= check(spxf_select_slot(0) == SPXN_OK, "SELECT S0");
    cleanup();

    fd = ok ? spxf_open(source, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC, 0)
            : SPXN_EROM;
    ok &= check(fd >= 0, "CREATE SOURCE");
    if (fd >= 0)
        ok &= check(spxf_write((uint8_t)fd, payload, 6u) == 6,
                    "WRITE SOURCE");
    if (fd >= 0)
        ok &= check(spxf_close((uint8_t)fd) == SPXN_OK, "CLOSE SOURCE");

    if (ok) ok &= check(spxf_rename(source, destination) == SPXN_OK, "RENAME");
    ok &= check(!path_exists(source), "SOURCE GONE");
    ok &= check(path_exists(destination), "DEST EXISTS");

    cleanup();
    (void)spxf_select_slot(0);
    if (ok) printf("PASS\n");
    else printf("FAIL ROM %u\n", (unsigned)spxn_rom_error());
    return ok ? 0 : 1;
}
