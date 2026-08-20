/* Bounded hardware proof for the public LSEEK contract.
 *
 * Success, returned DEHL and the following byte are reported separately so
 * the proof binds both the register result and the descriptor position.
 */

#include <stdint.h>
#include <stdio.h>

#include "spxf.h"
#include "spxn.h"
#include "spxn_rom.h"

static const char path[] = "/seek-proof";
static const char payload[] = "ABCDE";

static uint8_t check(uint8_t ok, const char *label)
{
    printf("%s %s\n", ok ? "OK" : "FAIL", label);
    return ok;
}

static void cleanup(void)
{
    spxf_close_all();
    (void)spxf_unlink(path);
}

int main(void)
{
    uint32_t reported = 0xFFFFFFFFUL;
    int16_t fd;
    int16_t count;
    char byte = 0;
    uint8_t ok = 1u;

    printf("SPXSEEK PROOF\n");
    ok &= check(spxn_rom_detect() == 1, "DETECT");
    ok &= check(spxf_select_slot(0) == SPXN_OK, "SELECT S0");
    cleanup();

    fd = ok ? spxf_open(path, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC, 0) : SPXN_EROM;
    ok &= check(fd >= 0, "CREATE");
    count = fd >= 0 ? spxf_write((uint8_t)fd, payload, 5u) : SPXN_EROM;
    ok &= check(count == 5, "WRITE 5");
    if (fd >= 0) ok &= check(spxf_close((uint8_t)fd) == SPXN_OK, "CLOSE W");

    fd = ok ? spxf_open(path, SPXF_RDONLY, 0) : SPXN_EROM;
    ok &= check(fd >= 0, "OPEN R");
    if (fd >= 0) ok &= check(spxf_seek((uint8_t)fd, 2, SPXF_SEEK_SET,
                                      &reported) == SPXN_OK, "LSEEK 2");
    printf("DEHL %04X:%04X\n", (unsigned)(reported >> 16),
           (unsigned)reported);
    count = fd >= 0 ? spxf_read((uint8_t)fd, &byte, 1u) : SPXN_EROM;
    ok &= check(count == 1 && byte == 'C', "READ C");
    if (fd >= 0) ok &= check(spxf_close((uint8_t)fd) == SPXN_OK, "CLOSE R");

    (void)spxf_unlink(path);
    (void)spxf_select_slot(0);
    if (ok) printf("PASS\n");
    else printf("FAIL ROM %u\n", (unsigned)spxn_rom_error());
    return ok ? 0 : 1;
}
