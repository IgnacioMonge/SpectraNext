/* Host tests for the storage backend (docs/storage.md).
 *
 * The interesting part is that the register conventions are not uniform:
 * READ takes its buffer in DE, WRITE in HL, and OPEN takes the complete
 * 16-bit flags word in DE. A shim that gets one of those wrong still compiles
 * and still looks right, so these tests assert on the registers.
 */

#include "fake_rom.h"
#include "../spxf.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static const char path[] = "/APP_CHAT.OVL";

/* Hand the leftovers of the previous test back, without asserting on
   those closes. */
static void reset(void)
{
    uint8_t leftover = spxf_open_count();

    fake_rom_reset(1);
    for (uint8_t i = 0; i < leftover; i++)
        fake_rom_expect((struct rom_step){ .addr = ROM_VCLOSE });
    spxf_close_all();
    fake_rom_reset(1);
}

static void test_open_passes_full_flags_word(void)
{
    reset();
    /* Handles come back in A; the path goes in HL because OPEN is an
       IXCALL. The proven ABI passes all 16 flag bits in DE. */
    fake_rom_expect((struct rom_step){
        .addr = ROM_OPEN,
        .check_hl = 1,
        .want_hl = (uint16_t)(uintptr_t)path,
        .check_de = 1,
        .want_de = SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC,
        .out_a = 3,
    });

    assert(spxf_open(path, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC, 0xB6) == 3);
    assert(spxf_open_count() == 1);
    assert(fake_rom_drained());
}

static void test_read_uses_de_and_write_uses_hl(void)
{
    char buf[32];

    reset();
    fake_rom_expect((struct rom_step){ .addr = ROM_OPEN, .out_a = 5 });
    assert(spxf_open(path, SPXF_RDWR, 0) == 5);

    assert(spxf_read(5, buf, 32768u) == SPXN_ECOUNT);
    assert(spxf_write(5, buf, 32768u) == SPXN_ECOUNT);

    fake_rom_expect((struct rom_step){
        .addr = ROM_READ,
        .check_a = 1,
        .want_a = 5,
        .check_de = 1,
        .want_de = (uint16_t)(uintptr_t)buf, /* READ: buffer in DE */
        .out_bc = 20,
    });
    assert(spxf_read(5, buf, sizeof buf) == 20);

    fake_rom_expect((struct rom_step){
        .addr = ROM_WRITE,
        .check_a = 1,
        .want_a = 5,
        .check_hl = 1,
        .want_hl = (uint16_t)(uintptr_t)buf, /* WRITE: buffer in HL */
        .check_bc = 1,
        .want_bc = 8,
        .out_bc = 8,
    });
    assert(spxf_write(5, buf, 8) == 8);

    assert(fake_rom_drained());
}

static void test_short_write_is_reported(void)
{
    char buf[8] = "abcd";

    reset();
    fake_rom_expect((struct rom_step){ .addr = ROM_OPEN, .out_a = 1 });
    (void)spxf_open(path, SPXF_WRONLY, 0);

    fake_rom_expect((struct rom_step){
        .addr = ROM_WRITE,
        .out_bc = 2,                       /* the disk took half of it */
    });
    assert(spxf_write(1, buf, 4) == 2);
    assert(fake_rom_drained());
}

static void test_handle_budget(void)
{
    reset();
    for (uint8_t i = 0; i < 4; i++) {
        fake_rom_expect((struct rom_step){
            .addr = ROM_OPEN,
            .out_a = (uint8_t)(10 + i),
        });
        assert(spxf_open(path, SPXF_RDONLY, 0) == 10 + i);
    }
    assert(spxf_open_count() == 4);

    /* The fifth must be refused here, not at the ROM: the script would
       fail the test if a fifth OPEN went out. */
    assert(spxf_open(path, SPXF_RDONLY, 0) == SPXF_EMAXOPEN);
    assert(fake_rom_drained());

    /* Closing frees a slot again. */
    fake_rom_expect((struct rom_step){
        .addr = ROM_VCLOSE,
        .check_a = 1,
        .want_a = 11,
    });
    assert(spxf_close(11) == 0);
    assert(spxf_open_count() == 3);
    assert(fake_rom_drained());
}

static void test_close_all_and_unknown_handle(void)
{
    reset();
    for (uint8_t i = 0; i < 3; i++) {
        fake_rom_expect((struct rom_step){
            .addr = ROM_OPEN,
            .out_a = (uint8_t)(20 + i),
        });
        (void)spxf_open(path, SPXF_RDONLY, 0);
    }

    /* A handle this backend never handed out is reported, but still
       closed: the ROM may have it even if we lost track. */
    fake_rom_expect((struct rom_step){
        .addr = ROM_VCLOSE,
        .check_a = 1,
        .want_a = 99,
    });
    assert(spxf_close(99) == SPXF_EBADF);
    assert(spxf_open_count() == 3);

    for (int i = 0; i < 3; i++)
        fake_rom_expect((struct rom_step){
            .addr = ROM_VCLOSE,
            .carry = (uint8_t)(i == 1),
            .out_a = (uint8_t)(i == 1 ? 0xED : 0),
        });
    spxf_close_all();
    assert(spxf_open_count() == 0);
    assert(spxn_rom_error() == 0xED);
    assert(fake_rom_drained());
}

static void fill_stat(void *arg)
{
    /* mode 0, uid 2, gid 4, size 6, atime 10, mtime 14 (stat.inc). */
    uint8_t *b = (uint8_t *)arg;
    b[0] = 0x00; b[1] = 0x80;                       /* S_IFREG */
    b[6] = 0x08; b[7] = 0x3D; b[8] = 0; b[9] = 0;   /* 15624 bytes */
    b[14] = 0x21; b[15] = 0x43; b[16] = 0x65; b[17] = 0x87;
}

static void test_stat_decodes_size_and_mtime(void)
{
    struct spxf_stat st;

    reset();
    fake_rom_expect((struct rom_step){
        .addr = ROM_STAT,
        .check_hl = 1,
        .want_hl = (uint16_t)(uintptr_t)path,
        .fill = fill_stat,
        .fill_arg = spxf_stat_buf,
    });

    assert(spxf_stat(path, &st) == SPXN_OK);
    assert(st.mode == 0x8000);
    assert(st.size == 15624u);
    assert(st.mtime == 0x87654321u);
    assert(fake_rom_drained());
}

static void test_commit_uses_the_flag(void)
{
    reset();
    fake_rom_expect((struct rom_step){
        .addr = ROM_CHMOD,
        .check_hl = 1,
        .want_hl = (uint16_t)(uintptr_t)path,
        .check_de = 1,
        .want_de = 0x8000,                 /* the XFS commit bit */
    });
    assert(spxf_commit(path) == SPXN_OK);

    fake_rom_expect((struct rom_step){ .addr = ROM_CHMOD, .carry = 1 });
    assert(spxf_commit(path) == SPXN_EROM);
    assert(fake_rom_drained());
}

static void test_failed_open_takes_no_slot(void)
{
    reset();
    fake_rom_expect((struct rom_step){
        .addr = ROM_OPEN,
        .carry = 1,
        .out_a = 0xFE,
    });

    assert(spxf_open(path, SPXF_RDONLY, 0) == SPXN_EROM);
    assert(spxn_rom_error() == 0xFE);
    assert(spxf_open_count() == 0);
    assert(fake_rom_drained());
}

static void test_vfs_operations_are_gated_and_close_all_recovers(void)
{
    struct spxf_stat st;
    char buf[4];

    reset();
    fake_rom_expect((struct rom_step){ .addr = ROM_OPEN, .out_a = 42 });
    assert(spxf_open(path, SPXF_RDONLY, 0) == 42);
    assert(spxf_open_count() == 1);
    assert(fake_rom_drained());

    /* A classic cartridge must not receive any VFS jump-table call. A
       failed close leaves ownership tracked until close_all can recover it. */
    fake_rom_reset(0);
    assert(spxf_open(path, SPXF_RDONLY, 0) == SPXN_ENOTSUP);
    assert(spxf_open_raw(path, SPXF_RDONLY) == SPXN_ENOTSUP);
    assert(spxf_read(42, buf, sizeof buf) == SPXN_ENOTSUP);
    assert(spxf_write(42, buf, sizeof buf) == SPXN_ENOTSUP);
    assert(spxf_close(42) == SPXN_ENOTSUP);
    assert(spxf_open_count() == 1);
    assert(spxf_unlink(path) == SPXN_ENOTSUP);
    assert(spxf_commit(path) == SPXN_ENOTSUP);
    assert(spxf_stat(path, &st) == SPXN_ENOTSUP);
    assert(fake_rom_position() == 0);

    spxf_close_all();
    assert(spxf_open_count() == 0);
    assert(fake_rom_position() == 0);
    fake_rom_reset(1);
}

int main(void)
{
    test_open_passes_full_flags_word();
    test_read_uses_de_and_write_uses_hl();
    test_short_write_is_reported();
    test_handle_budget();
    test_close_all_and_unknown_handle();
    test_stat_decodes_size_and_mtime();
    test_commit_uses_the_flag();
    test_failed_open_takes_no_slot();
    test_vfs_operations_are_gated_and_close_all_recovers();

    printf("all storage rules hold\n");
    return 0;
}
