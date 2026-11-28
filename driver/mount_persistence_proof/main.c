/* Two-boot proof for the local MOUNTS replacement. Leave the evidence on XFS. */
#include <input.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "spxf.h"
#include "spxn_rom.h"

static const char target[] = "/MTS_B";
static const char temp[] = "/MTS_PT";
static const char marker[] = "/MTS_PWR";
static const char baseline[] = "BASE";
static const char old[] = "LOCAL";
static const char replacement[] = "ATOM";
static const char ready[] = "MTS-PWR-1";
static char bytes[sizeof ready - 1u];

extern void con_putc(uint8_t c) SPXN_FASTCALL;

static void say(const char *s)
{
    printf("%s\n", s);
    while (*s) con_putc((uint8_t)*s++);
    con_putc('\n');
}

static int fail(const char *step)
{
    say("FAIL MTS PERSIST");
    say(step);
    return 1;
}

enum file_result { IO_ERROR, ABSENT, MATCH, DIFFERENT };

static enum file_result inspect(const char *path, const char *expected, uint16_t length)
{
    uint32_t size;
    uint16_t done = 0u;
    int16_t fd, count;
    enum file_result result = IO_ERROR;

    fd = spxf_open(path, SPXF_RDONLY, 0u);
    if (fd < 0)
        return fd == SPXN_EROM && spxn_rom_error() == ROM_ERR_ENOENT ? ABSENT : IO_ERROR;
    if (!expected) result = DIFFERENT;
    else if (spxf_seek((uint8_t)fd, 0, SPXF_SEEK_END, &size) == SPXN_OK) {
        if (size != length) result = DIFFERENT;
        else if (spxf_seek((uint8_t)fd, 0, SPXF_SEEK_SET, &size) == SPXN_OK && size == 0u) {
            while (done < length) {
                count = spxf_read((uint8_t)fd, bytes + done, length - done);
                if (count <= 0) break;
                done += (uint16_t)count;
            }
            if (done == length) result = memcmp(bytes, expected, length) ? DIFFERENT : MATCH;
        }
    }
    return spxf_close((uint8_t)fd) == SPXN_OK ? result : IO_ERROR;
}

static uint8_t write_file(const char *path, const char *data, uint16_t length)
{
    int16_t fd, count;
    fd = spxf_open(path, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC, 0u);
    if (fd < 0) return 0u;
    while (length) {
        count = spxf_write((uint8_t)fd, data, length);
        if (count <= 0) break;
        data += count;
        length -= (uint16_t)count;
    }
    return spxf_close((uint8_t)fd) == SPXN_OK && length == 0u;
}

static int prepare(void)
{
    enum file_result existing;

    if (inspect(marker, NULL, 0u) != ABSENT || inspect(temp, NULL, 0u) != ABSENT)
        return fail("MARKER OR TEMP NOT FREE");
    existing = inspect(target, replacement, sizeof replacement - 1u);
    if (existing == IO_ERROR ||
        (existing == DIFFERENT && inspect(target, old, sizeof old - 1u) != MATCH))
        return fail("UNEXPECTED /MTS_B");

    /* Seed a different committed value so an older ATOM cannot pass boot 2. */
    if (spxf_replace_atomic(target, temp, baseline, sizeof baseline - 1u) != SPXN_OK ||
        inspect(temp, NULL, 0u) != ABSENT)
        return fail("BASELINE");
    if (!write_file(target, old, sizeof old - 1u) ||
        inspect(target, old, sizeof old - 1u) != MATCH)
        return fail("LOCAL FIXTURE");
    say("OK /MTS_B READ 5 LOCAL");
    if (spxf_replace_atomic(target, temp, replacement, sizeof replacement - 1u) != SPXN_OK)
        return fail("ATOMIC REPLACE");
    if (inspect(target, replacement, sizeof replacement - 1u) != MATCH)
        return fail("IMMEDIATE READBACK");
    if (inspect(temp, NULL, 0u) != ABSENT)
        return fail("TEMP STILL PRESENT");

    /* Commit only the marker after the replacement. Boot 2 reads both files. */
    if (!write_file(marker, ready, sizeof ready - 1u) ||
        spxf_commit(marker) != SPXN_OK || inspect(marker, ready, sizeof ready - 1u) != MATCH)
        return fail("MARKER WRITE");
    say("OK /MTS_B READ 4 ATOM");
    say("READY MTS PERSIST 1/2");
    say("POWER OFF SPECTRUM");
    return 0;
}

static int verify(void)
{
    if (inspect(marker, ready, sizeof ready - 1u) != MATCH)
        return fail("TEST MARKER MISSING OR INVALID");
    if (inspect(target, replacement, sizeof replacement - 1u) != MATCH)
        return fail("BOOT READBACK /MTS_B");
    if (inspect(temp, NULL, 0u) != ABSENT)
        return fail("TEMP STILL PRESENT");
    say("OK /MTS_B READ 4 ATOM");
    say("PASS MTS PERSIST 2/2");
    return 0;
}

int main(void)
{
    int key;
    say("XFS MOUNTS PERSISTENCE");
    if (spxn_rom_detect() != 1 || spxf_select_slot(0u) != SPXN_OK)
        return fail("LOCAL SLOT 0");
    say("1 PREPARE  2 VERIFY AFTER BOOT");
    in_wait_nokey();
    do {
        key = in_inkey();
    } while (key != '1' && key != '2');
    return key == '1' ? prepare() : verify();
}
