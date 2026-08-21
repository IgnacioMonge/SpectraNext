/* Two-run hardware proof for XFS directory persistence (porting Q9). */

#include <stdint.h>
#include <stdio.h>

#include "spxf.h"
#include "spxn.h"
#include "spxn_rom.h"

#define FLAG_DIR_COMMIT   1u
#define FLAG_CHILD_COMMIT 2u

static const char control_path[] = "/q9-control";
static const char dir_path[] = "/q9-dir";
static const char parent_path[] = "/q9-parent";
static const char child_path[] = "/q9-parent/child";
static const uint8_t child_data[] = { 'C', 'H', 'I', 'L', 'D' };

static uint8_t check(uint8_t ok, const char *label)
{
    printf("%s %s\n", ok ? "OK" : "FAIL", label);
    return ok;
}

static uint8_t directory_exists(const char *path, uint8_t *error)
{
    int16_t dir = spxf_opendir(path);

    if (error) *error = 0u;
    if (dir < 0) {
        if (error) *error = spxn_rom_error();
        return 0u;
    }
    (void)spxf_closedir((uint8_t)dir);
    return 1u;
}

static uint8_t write_file(const char *path, const uint8_t *data, uint16_t len)
{
    int16_t fd = spxf_open(path, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC, 0);
    uint8_t ok;

    if (fd < 0) return 0u;
    ok = spxf_write((uint8_t)fd, data, len) == (int16_t)len;
    if (spxf_close((uint8_t)fd) != SPXN_OK) ok = 0u;
    return ok;
}

static uint8_t read_file(const char *path, uint8_t *data, uint16_t len,
                         uint8_t *error)
{
    int16_t fd = spxf_open(path, SPXF_RDONLY, 0);
    int16_t count;
    uint8_t ok;

    if (error) *error = 0u;
    if (fd < 0) {
        if (error) *error = spxn_rom_error();
        return 0u;
    }
    count = spxf_read((uint8_t)fd, data, len);
    ok = count == (int16_t)len;
    if (count < 0 && error) *error = spxn_rom_error();
    if (spxf_close((uint8_t)fd) != SPXN_OK) {
        if (error && *error == 0u) *error = spxn_rom_error();
        ok = 0u;
    }
    return ok;
}

static uint8_t same_bytes(const uint8_t *left, const uint8_t *right,
                          uint16_t len)
{
    while (len != 0u) {
        if (*left++ != *right++) return 0u;
        --len;
    }
    return 1u;
}

/* 0 = absent, 1 = valid, 2 = present but invalid. */
static uint8_t load_control(uint8_t *flags)
{
    uint8_t record[5];
    int16_t fd = spxf_open(control_path, SPXF_RDONLY, 0);
    uint8_t ok;

    if (fd < 0) return 0u;
    ok = spxf_read((uint8_t)fd, record, sizeof record) == sizeof record;
    if (spxf_close((uint8_t)fd) != SPXN_OK) ok = 0u;
    if (!ok || record[0] != 'Q' || record[1] != '9' || record[2] != '1' ||
        (uint8_t)(record[3] ^ record[4]) != 0xFFu)
        return 2u;
    *flags = record[3];
    return 1u;
}

static uint8_t arm_proof(void)
{
    uint8_t flags = 0u;
    uint8_t record[5] = { 'Q', '9', '1', 0, 0 };
    uint8_t buf[sizeof child_data];
    uint8_t ok = 1u;

    if (directory_exists(dir_path, 0) || directory_exists(parent_path, 0) ||
        read_file(child_path, buf, sizeof buf, 0)) {
        printf("FAIL STALE Q9 PATHS\n");
        return 0u;
    }

    ok &= check(spxf_mkdir(dir_path) == SPXN_OK, "MKDIR DIR");
    if (ok && spxf_commit(dir_path) == SPXN_OK) flags |= FLAG_DIR_COMMIT;
    printf("DIR CHMOD %s\n", (flags & FLAG_DIR_COMMIT) ? "YES" : "NO");

    ok &= check(spxf_mkdir(parent_path) == SPXN_OK, "MKDIR PARENT");
    if (ok) ok &= check(write_file(child_path, child_data, sizeof child_data),
                        "CREATE CHILD");
    if (ok && spxf_commit(child_path) == SPXN_OK) flags |= FLAG_CHILD_COMMIT;
    printf("CHILD CHMOD %s\n", (flags & FLAG_CHILD_COMMIT) ? "YES" : "NO");

    if (!ok) return 0u;
    ok &= check(directory_exists(dir_path, 0), "DIR PRESENT");
    ok &= check(directory_exists(parent_path, 0), "PARENT PRESENT");
    ok &= check(read_file(child_path, buf, sizeof buf, 0) &&
                same_bytes(buf, child_data, sizeof buf), "CHILD READ");
    if (!ok) return 0u;

    record[3] = flags;
    record[4] = (uint8_t)(flags ^ 0xFFu);
    ok &= check(write_file(control_path, record, sizeof record), "CONTROL WRITE");
    if (ok) ok &= check(spxf_commit(control_path) == SPXN_OK, "CONTROL COMMIT");
    if (!ok) return 0u;

    printf("ARMED\n");
    printf("POWER OFF SPECTRUM\n");
    printf("POWER ON; RUN AGAIN\n");
    return 1u;
}

static uint8_t verify_proof(uint8_t flags)
{
    uint8_t child_buf[sizeof child_data];
    uint8_t dir_error;
    uint8_t parent_error;
    uint8_t child_error;
    uint8_t dir_kept = directory_exists(dir_path, &dir_error);
    uint8_t parent_kept = directory_exists(parent_path, &parent_error);
    uint8_t child_kept = read_file(child_path, child_buf, sizeof child_buf,
                                   &child_error) &&
                         same_bytes(child_buf, child_data, sizeof child_buf);
    uint8_t durable = 0u;

    printf("VERIFY AFTER POWER CYCLE\n");
    printf("DIR CHMOD %s\n", (flags & FLAG_DIR_COMMIT) ? "YES" : "NO");
    printf("DIR PERSIST %s\n", dir_kept ? "YES" : "NO");
    if (!dir_kept) printf("DIR ROM %u\n", (unsigned)dir_error);
    printf("CHILD CHMOD %s\n", (flags & FLAG_CHILD_COMMIT) ? "YES" : "NO");
    printf("PARENT PERSIST %s\n", parent_kept ? "YES" : "NO");
    if (!parent_kept) printf("PARENT ROM %u\n", (unsigned)parent_error);
    printf("CHILD PERSIST %s\n", child_kept ? "YES" : "NO");
    if (!child_kept) printf("CHILD ROM %u\n", (unsigned)child_error);

    if ((flags & FLAG_DIR_COMMIT) && dir_kept) durable = 1u;
    if ((flags & FLAG_CHILD_COMMIT) && parent_kept && child_kept) durable = 1u;
    printf("CFG DURABLE %s\n", durable ? "YES" : "NO");
    printf("PASS OBSERVED\n");
    return 1u;
}

int main(void)
{
    uint8_t flags = 0u;
    uint8_t phase;
    uint8_t ok = 1u;

    printf("SPX COMMIT Q9\n");
    ok &= check(spxn_rom_detect() == 1, "DETECT");
    ok &= check(spxf_select_slot(0) == SPXN_OK, "SELECT S0");
    if (!ok) return 1;

    phase = load_control(&flags);
    if (phase == 2u) {
        printf("FAIL CONTROL INVALID\n");
        return 1;
    }
    if (phase == 1u) return verify_proof(flags) ? 0 : 1;
    return arm_proof() ? 0 : 1;
}
