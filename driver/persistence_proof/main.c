/* Q15: three-boot XFS persistence observations, without layer inference.
 * Use only on local slot 0, with USB storage ejected. Never cleans old evidence.
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "spxf.h"
#include "spxn_rom.h"

extern void con_putc(uint8_t c) SPXN_FASTCALL;

enum { OVERWRITE, SHADOW, UPDATE, ATOMIC, TEMP, ARMED, RUNNING, DONE, PATH_COUNT };
static const char *const paths[] = {
    "/q15-over", "/q15-shadow", "/q15-update", "/q15-atomic",
    "/q15-temp", "/q15-armed", "/q15-running", "/q15-done"
};
static const uint8_t old_data[] = "ABCDEF";
static const uint8_t new_data[] = "NEW-COMPLETE";
static const uint8_t updated_data[] = "ABxyEF";
static const uint8_t armed_data[] = "Q15-ARMED";
static const uint8_t running_data[] = "Q15-RUNNING";
/* Q,1,5, overwrite commit errno, shadow unlink errno, update open errno,
 * update commit errno (255 when not opened), XOR checksum. */
static uint8_t record[8];
static uint8_t scratch[32];
static char name[256];
static char line[64];
static uint8_t last_error;

static void say(const char *text)
{
    printf("%s\n", text);
    while (*text) con_putc((uint8_t)*text++);
    con_putc('\n');
}

static int fail(const char *stage)
{
    sprintf(line, "%s ERR %u", stage, (unsigned)last_error);
    say("FAIL XFS Q15");
    say(line);
    return 1;
}

static uint8_t rom_ok(int16_t result)
{
    if (result == SPXN_OK) return 1u;
    last_error = spxn_rom_error();
    return 0u;
}

/* Check exact size before reading; do not use an extra read past EOF. */
static uint8_t verify(uint8_t path, const uint8_t *bytes, uint16_t length)
{
    uint32_t size;
    int16_t fd, count;
    uint16_t done = 0u;
    fd = spxf_open(paths[path], SPXF_RDONLY, 0u);
    if (fd < 0) { last_error = spxn_rom_error(); return 0u; }
    if (!rom_ok(spxf_seek((uint8_t)fd, 0, SPXF_SEEK_END, &size))) goto bad;
    if (size != length || length > sizeof scratch) goto mismatch;
    if (!rom_ok(spxf_seek((uint8_t)fd, 0, SPXF_SEEK_SET, &size))) goto bad;
    if (size != 0u) goto mismatch;
    while (done != length) {
        count = spxf_read((uint8_t)fd, scratch + done, length - done);
        if (count < 0) { last_error = spxn_rom_error(); goto bad; }
        if (count == 0 || (uint16_t)count > length - done) goto mismatch;
        done += (uint16_t)count;
    }
    if (bytes && memcmp(scratch, bytes, length)) goto mismatch;
    return rom_ok(spxf_close((uint8_t)fd));
mismatch:
    last_error = 0xFEu;
bad:
    (void)spxf_close((uint8_t)fd);
    return 0u;
}

static uint8_t write_open(uint8_t fd, const uint8_t *bytes, uint16_t length)
{
    int16_t count;
    while (length) {
        count = spxf_write(fd, bytes, length);
        if (count < 0) { last_error = spxn_rom_error(); return 0u; }
        if (!count || (uint16_t)count > length) { last_error = 0xFEu; return 0u; }
        bytes += count;
        length -= (uint16_t)count;
    }
    return 1u;
}

static uint8_t write_file(uint8_t path, const uint8_t *bytes, uint16_t length)
{
    int16_t fd = spxf_open(paths[path], SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC, 0u);
    if (fd < 0) { last_error = spxn_rom_error(); return 0u; }
    if (!write_open((uint8_t)fd, bytes, length)) {
        (void)spxf_close((uint8_t)fd);
        return 0u;
    }
    return rom_ok(spxf_close((uint8_t)fd));
}

static uint8_t create_committed(uint8_t path, const uint8_t *bytes, uint16_t length)
{
    return write_file(path, bytes, length) &&
        rom_ok(spxf_commit(paths[path])) && verify(path, bytes, length);
}

/* EIO is recorded as an observation here, never normalized by production code.
 * Its durability assertion is deferred until the following physical boot. */
static uint8_t observe_commit(uint8_t path, uint8_t *error)
{
    spxn_rom_error_clear();
    if (spxf_commit(paths[path]) == SPXN_OK) *error = 0u;
    else {
        *error = last_error = spxn_rom_error();
        if (*error != ROM_ERR_EIO) return 0u;
    }
    return 1u;
}

/* Positive root scan avoids classifying a failed OPEN as path absence. */
static uint8_t inventory(uint8_t *mask)
{
    int16_t dir, result;
    uint8_t i;
    *mask = 0u;
    dir = spxf_opendir("/");
    if (dir < 0) { last_error = spxn_rom_error(); return 0u; }
    for (;;) {
        result = spxf_readdir((uint8_t)dir, name);
        if (result == SPXF_EOF) break;
        if (result != SPXN_OK) {
            last_error = spxn_rom_error();
            (void)spxf_closedir((uint8_t)dir);
            return 0u;
        }
        for (i = 0u; i < PATH_COUNT; ++i)
            if (!strcmp(name, paths[i] + 1)) *mask |= (uint8_t)(1u << i);
    }
    return rom_ok(spxf_closedir((uint8_t)dir));
}

static uint8_t valid_record(void)
{
    uint8_t i, checksum = 0xFFu;
    for (i = 0u; i < sizeof record - 1u; ++i) checksum ^= record[i];
    return record[0] == 'Q' && record[1] == '1' && record[2] == '5' &&
        (record[3] == 0u || record[3] == ROM_ERR_EIO) &&
        (record[4] == 0u || record[4] == ROM_ERR_EIO) &&
        (record[5] == 0u || record[5] == ROM_ERR_ENOENT || record[5] == ROM_ERR_EIO) &&
        (record[5] ? record[6] == 255u : (record[6] == 0u || record[6] == ROM_ERR_EIO)) &&
        checksum == record[7];
}

static void observations(void)
{
    sprintf(line, "OVER COMMIT %u / SHADOW UNLINK %u", (unsigned)record[3], (unsigned)record[4]);
    say(line);
    sprintf(line, "UPDATE OPEN %u / COMMIT %u", (unsigned)record[5], (unsigned)record[6]);
    say(line);
}

static int setup(void)
{
    uint8_t i;
    for (i = OVERWRITE; i <= ATOMIC; ++i)
        if (!create_committed(i, old_data, sizeof old_data - 1u)) return fail("SETUP FILE");
    if (!create_committed(ARMED, armed_data, sizeof armed_data - 1u)) return fail("ARMED");
    say("SETUP XFS Q15 1/3");
    say("POWER OFF SPECTRUM; KEEP CART POWER");
    return 0;
}

static int exercise(void)
{
    int16_t fd, result;
    uint32_t position;
    uint8_t i, mask, checksum = 0xFFu;
    for (i = OVERWRITE; i <= ATOMIC; ++i)
        if (!verify(i, old_data, sizeof old_data - 1u)) return fail("BOOT OLD");
    /* An interrupted/failed exercise must never silently run a second time. */
    if (!create_committed(RUNNING, running_data, sizeof running_data - 1u)) return fail("RUNNING");
    memset(record, 0, sizeof record);
    record[0] = 'Q'; record[1] = '1'; record[2] = '5'; record[6] = 255u;

    if (!write_file(OVERWRITE, new_data, sizeof new_data - 1u) ||
        !verify(OVERWRITE, new_data, sizeof new_data - 1u) ||
        !observe_commit(OVERWRITE, &record[3]) ||
        !verify(OVERWRITE, new_data, sizeof new_data - 1u)) return fail("OVERWRITE");

    if (!write_file(SHADOW, new_data, sizeof new_data - 1u) ||
        !verify(SHADOW, new_data, sizeof new_data - 1u)) return fail("SHADOW WRITE");
    spxn_rom_error_clear();
    result = spxf_unlink(paths[SHADOW]);
    if (result != SPXN_OK) {
        record[4] = last_error = spxn_rom_error();
        if (record[4] != ROM_ERR_EIO) return fail("SHADOW UNLINK");
    }
    if (!verify(SHADOW, record[4] ? new_data : old_data,
                record[4] ? sizeof new_data - 1u : sizeof old_data - 1u)) return fail("SHADOW VIEW");

    spxn_rom_error_clear();
    fd = spxf_open(paths[UPDATE], SPXF_WRONLY, 0u);
    if (fd < 0) {
        record[5] = last_error = spxn_rom_error();
        if (record[5] != ROM_ERR_ENOENT && record[5] != ROM_ERR_EIO) return fail("UPDATE OPEN");
        if (!verify(UPDATE, old_data, sizeof old_data - 1u)) return fail("UPDATE OLD");
    } else {
        if (!rom_ok(spxf_seek((uint8_t)fd, 2, SPXF_SEEK_SET, &position))) goto update_bad;
        if (position != 2u) { last_error = 0xFEu; goto update_bad; }
        if (!write_open((uint8_t)fd, updated_data + 2, 2u)) goto update_bad;
        if (!rom_ok(spxf_close((uint8_t)fd))) return fail("UPDATE CLOSE");
        if (!observe_commit(UPDATE, &record[6]) ||
            !verify(UPDATE, updated_data, sizeof updated_data - 1u)) return fail("UPDATE");
    }

    if (!rom_ok(spxf_replace_atomic(paths[ATOMIC], paths[TEMP], new_data,
                                    sizeof new_data - 1u)) ||
        !verify(ATOMIC, new_data, sizeof new_data - 1u)) return fail("ATOMIC");
    /* No commit after RENAME: the next boot tests the native helper's contract. */
    if (!inventory(&mask) || mask != 0x6Fu) { last_error = 0xFEu; return fail("TEMP/STATE"); }
    for (i = 0u; i < sizeof record - 1u; ++i) checksum ^= record[i];
    record[7] = checksum;
    if (!create_committed(DONE, record, sizeof record)) return fail("DONE");
    observations();
    say("OBSERVED XFS Q15 2/3");
    say("POWER OFF SPECTRUM; KEEP CART POWER");
    return 0;
update_bad:
    (void)spxf_close((uint8_t)fd);
    return fail("UPDATE WRITE");
}

static int durable(void)
{
    if (!verify(DONE, NULL, sizeof record)) return fail("DONE READ");
    memcpy(record, scratch, sizeof record);
    if (!valid_record()) { last_error = 0xFEu; return fail("DONE RECORD"); }
    if (!verify(RUNNING, running_data, sizeof running_data - 1u) ||
        !verify(OVERWRITE, new_data, sizeof new_data - 1u) ||
        !verify(SHADOW, record[4] ? new_data : old_data,
                record[4] ? sizeof new_data - 1u : sizeof old_data - 1u) ||
        !verify(UPDATE, record[5] ? old_data : updated_data, sizeof old_data - 1u) ||
        !verify(ATOMIC, new_data, sizeof new_data - 1u)) return fail("DURABILITY");
    observations();
    say("PASS XFS Q15 3/3");
    return 0;
}

int main(void)
{
    uint8_t mask;
    last_error = 0u;
    say("SPX XFS Q15 / NO USB STORAGE");
    if (spxn_rom_detect() != 1) return fail("DETECT");
    if (spxf_open_count()) return fail("OWNED HANDLES");
    if (!rom_ok(spxf_select_slot(0u)) || !inventory(&mask)) return fail("INVENTORY");
    if (!mask) return setup();
    if (mask != 0x2Fu && mask != 0xEFu) { last_error = mask; return fail("STALE/INTERRUPTED"); }
    if (!verify(ARMED, armed_data, sizeof armed_data - 1u)) return fail("ARMED READ");
    return mask == 0x2Fu ? exercise() : durable();
}
