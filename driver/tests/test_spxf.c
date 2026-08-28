/* Host tests for the storage backend (docs/storage.md).
 *
 * The interesting part is that the register conventions are not uniform:
 * READ takes its buffer in DE, WRITE in HL, and OPEN takes full words in
 * DE (flags) and BC (mode). A shim that gets one of those wrong still compiles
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
    for (uint8_t i = 0; i < leftover; i++) {
        struct rom_step s = { 0 };
        s.addr = ROM_VCLOSE;
        fake_rom_expect(s);
    }
    spxf_close_all();
    fake_rom_reset(1);
}

static void test_open_passes_full_flags_and_mode(void)
{
    reset();
    /* Handles come back in A; the path goes in HL because OPEN is an
       IXCALL. The hardware-proven words land in DE and BC. */
    struct rom_step s = { 0 };
    s.addr = ROM_OPEN;
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)path;
    s.check_de = 1;
    s.want_de = SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC;
    s.check_bc = 1;
    s.want_bc = 0x01B6;
    s.out_a = 3;
    fake_rom_expect(s);

    assert(spxf_open(path, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC, 0x01B6) == 3);
    assert(spxf_open_count() == 1);
    assert(fake_rom_drained());
}

static void test_read_uses_de_and_write_uses_hl(void)
{
    char buf[32];

    reset();
    struct rom_step o = { 0 };
    o.addr = ROM_OPEN;
    o.out_a = 5;
    fake_rom_expect(o);
    assert(spxf_open(path, SPXF_RDWR, 0) == 5);

    struct rom_step r = { 0 };
    r.addr = ROM_READ;
    r.check_a = 1;
    r.want_a = 5;
    r.check_de = 1;
    r.want_de = (uint16_t)(uintptr_t)buf;   /* READ: buffer in DE */
    r.out_bc = 20;
    fake_rom_expect(r);
    assert(spxf_read(5, buf, sizeof buf) == 20);

    struct rom_step w = { 0 };
    w.addr = ROM_WRITE;
    w.check_a = 1;
    w.want_a = 5;
    w.check_hl = 1;
    w.want_hl = (uint16_t)(uintptr_t)buf;   /* WRITE: buffer in HL */
    w.check_bc = 1;
    w.want_bc = 8;
    w.out_bc = 8;
    fake_rom_expect(w);
    assert(spxf_write(5, buf, 8) == 8);

    assert(fake_rom_drained());
}

static void test_short_write_is_reported(void)
{
    char buf[8] = "abcd";

    reset();
    struct rom_step o = { 0 };
    o.addr = ROM_OPEN;
    o.out_a = 1;
    fake_rom_expect(o);
    (void)spxf_open(path, SPXF_WRONLY, 0);

    struct rom_step w = { 0 };
    w.addr = ROM_WRITE;
    w.out_bc = 2;                           /* the disk took half of it */
    fake_rom_expect(w);
    assert(spxf_write(1, buf, 4) == 2);
    assert(fake_rom_drained());
}

static void test_handle_budget(void)
{
    reset();
    for (uint8_t i = 0; i < 4; i++) {
        struct rom_step o = { 0 };
        o.addr = ROM_OPEN;
        o.out_a = (uint8_t)(10 + i);
        fake_rom_expect(o);
        assert(spxf_open(path, SPXF_RDONLY, 0) == 10 + i);
    }
    assert(spxf_open_count() == 4);

    /* The fifth must be refused here, not at the ROM: the script would
       fail the test if a fifth OPEN went out. */
    assert(spxf_open(path, SPXF_RDONLY, 0) == SPXF_EMAXOPEN);
    assert(fake_rom_drained());

    /* Closing frees a slot again. */
    struct rom_step c = { 0 };
    c.addr = ROM_VCLOSE;
    c.check_a = 1;
    c.want_a = 11;
    fake_rom_expect(c);
    assert(spxf_close(11) == 0);
    assert(spxf_open_count() == 3);
    assert(fake_rom_drained());
}

static void test_close_all_and_unknown_handle(void)
{
    reset();
    for (uint8_t i = 0; i < 3; i++) {
        struct rom_step o = { 0 };
        o.addr = ROM_OPEN;
        o.out_a = (uint8_t)(20 + i);
        fake_rom_expect(o);
        (void)spxf_open(path, SPXF_RDONLY, 0);
    }

    /* Never pass an arbitrary handle from another owner to the ROM. */
    assert(spxf_close(99) == SPXF_EBADF);
    assert(spxf_closedir(99) == SPXF_EBADF);
    assert(spxf_open_count() == 3);

    for (int i = 0; i < 3; i++) {
        struct rom_step x = { 0 };
        x.addr = ROM_VCLOSE;
        fake_rom_expect(x);
    }
    spxf_close_all();
    assert(spxf_open_count() == 0);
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
    static uint8_t raw[SPXF_STAT_RAW_SIZE];

    reset();
    struct rom_step s = { 0 };
    s.addr = ROM_STAT;
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)path;
    s.check_de = 1;
    s.want_de = (uint16_t)(uintptr_t)raw;
    s.fill = fill_stat;
    s.fill_arg = raw;
    fake_rom_expect(s);

    assert(spxf_stat(path, &st, raw) == SPXN_OK);
    assert(st.mode == 0x8000);
    assert(st.size == 15624u);
    assert(st.mtime == 0x87654321u);
    assert(fake_rom_drained());
}

static void test_commit_uses_the_flag(void)
{
    reset();
    struct rom_step s = { 0 };
    s.addr = ROM_CHMOD;
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)path;
    s.check_de = 1;
    s.want_de = 0x8000;                     /* the XFS commit bit */
    fake_rom_expect(s);
    assert(spxf_commit(path) == SPXN_OK);

    struct rom_step bad = { 0 };
    bad.addr = ROM_CHMOD;
    bad.carry = 1;
    fake_rom_expect(bad);
    assert(spxf_commit(path) == SPXN_EROM);
    assert(fake_rom_drained());
}

static void test_failed_open_takes_no_slot(void)
{
    reset();
    struct rom_step s = { 0 };
    s.addr = ROM_OPEN;
    s.carry = 1;
    s.out_a = 0xFE;
    fake_rom_expect(s);

    assert(spxf_open(path, SPXF_RDONLY, 0) == SPXN_EROM);
    assert(spxn_rom_error() == 0xFEu);
    assert(spxf_open_count() == 0);
    assert(fake_rom_drained());
}

static void test_seek_uses_signed_dehl_and_returns_position(void)
{
    uint32_t position = 0;

    reset();
    {
        struct rom_step o = { 0 };
        o.addr = ROM_OPEN;
        o.out_a = 5;
        fake_rom_expect(o);
        assert(spxf_open(path, SPXF_RDWR, 0) == 5);
    }
    {
        struct rom_step s = { 0 };
        s.addr = ROM_LSEEK;
        s.check_a = 1;
        s.want_a = 5;
        s.check_bc = 1;
        s.want_bc = SPXF_SEEK_END;
        s.check_de = 1;
        s.want_de = 0xFFFFu;
        s.check_hl = 1;
        s.want_hl = 0xFFE0u;              /* signed offset -32 */
        s.out_de = 0x0001u;
        s.out_hl = 0x2345u;
        fake_rom_expect(s);
        assert(spxf_seek(5, -32, SPXF_SEEK_END, &position) == SPXN_OK);
        assert(position == 0x00012345u);
    }
    assert(fake_rom_drained());
}

static void test_mkdir_uses_path_in_hl(void)
{
    reset();
    struct rom_step s = { 0 };
    s.addr = ROM_MKDIR;
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)path;
    fake_rom_expect(s);
    assert(spxf_mkdir(path) == SPXN_OK);

    struct rom_step bad = { 0 };
    bad.addr = ROM_MKDIR;
    bad.carry = 1;
    fake_rom_expect(bad);
    assert(spxf_mkdir(path) == SPXN_EROM);
    assert(fake_rom_drained());
}

static void test_unlink_uses_path_in_hl(void)
{
    reset();
    {
        struct rom_step s = { 0 };
        s.addr = ROM_UNLINK;
        s.check_hl = 1;
        s.want_hl = (uint16_t)(uintptr_t)path;
        fake_rom_expect(s);
        assert(spxf_unlink(path) == SPXN_OK);
    }
    {
        struct rom_step s = { 0 };
        s.addr = ROM_UNLINK;
        s.carry = 1;
        fake_rom_expect(s);
        assert(spxf_unlink(path) == SPXN_EROM);
    }
    assert(fake_rom_drained());
}

static void test_rmdir_uses_path_in_hl(void)
{
    reset();
    {
        struct rom_step s = { 0 };
        s.addr = ROM_RMDIR;
        s.check_hl = 1;
        s.want_hl = (uint16_t)(uintptr_t)path;
        fake_rom_expect(s);
        assert(spxf_rmdir(path) == SPXN_OK);
    }
    {
        struct rom_step s = { 0 };
        s.addr = ROM_RMDIR;
        s.carry = 1;
        fake_rom_expect(s);
        assert(spxf_rmdir(path) == SPXN_EROM);
    }
    assert(fake_rom_drained());
}

static void test_rename_uses_both_paths(void)
{
    static const char destination[] = "/RENAMED.OVL";

    reset();
    {
        struct rom_step s = { 0 };
        s.addr = ROM_RENAME;
        s.check_hl = 1;
        s.want_hl = (uint16_t)(uintptr_t)path;
        s.check_de = 1;
        s.want_de = (uint16_t)(uintptr_t)destination;
        fake_rom_expect(s);
        assert(spxf_rename(path, destination) == SPXN_OK);
    }
    {
        struct rom_step s = { 0 };
        s.addr = ROM_RENAME;
        s.carry = 1;
        s.out_a = 0x02;
        fake_rom_expect(s);
        assert(spxf_rename(path, destination) == SPXN_EROM);
        assert(spxn_rom_error() == 0x02u);
    }
    assert(fake_rom_drained());
}

static void test_directory_calls_use_directory_close(void)
{
    char name[256];

    reset();
    struct rom_step o = { 0 };
    o.addr = ROM_OPENDIR;
    o.check_hl = 1;
    o.want_hl = (uint16_t)(uintptr_t)path;
    o.out_a = 7;
    fake_rom_expect(o);
    assert(spxf_opendir(path) == 7);
    assert(spxf_open_count() == 1);

    struct rom_step r = { 0 };
    r.addr = ROM_READDIR;
    r.check_a = 1;
    r.want_a = 7;
    r.check_de = 1;
    r.want_de = (uint16_t)(uintptr_t)name;
    fake_rom_expect(r);
    assert(spxf_readdir(7, name) == SPXN_OK);

    struct rom_step c = { 0 };
    c.addr = ROM_CLOSEDIR;
    c.check_a = 1;
    c.want_a = 7;
    fake_rom_expect(c);
    assert(spxf_closedir(7) == SPXN_OK);
    assert(spxf_open_count() == 0);
    assert(fake_rom_drained());
}

static void test_readdir_eof_is_stable_without_rom_error(void)
{
    char name[256];
    int16_t result;

    reset();
    struct rom_step o = { 0 };
    o.addr = ROM_OPENDIR;
    o.out_a = 7;
    fake_rom_expect(o);
    assert(spxf_opendir(path) == 7);

    struct rom_step r = { 0 };
    r.addr = ROM_READDIR;
    r.check_a = 1;
    r.want_a = 7;
    r.check_de = 1;
    r.want_de = (uint16_t)(uintptr_t)name;
    r.carry = 1;
    r.out_a = ROM_ERR_EOF;
    fake_rom_expect(r);
    result = spxf_readdir(7, name);
    assert(result == SPXF_EOF);

    /* A later ROM failure replaces the shared diagnostic byte, but not the
       already returned EOF classification. */
    struct rom_step c = { 0 };
    c.addr = ROM_CLOSEDIR;
    c.check_a = 1;
    c.want_a = 7;
    c.carry = 1;
    c.out_a = 0xFE;
    fake_rom_expect(c);
    assert(spxf_closedir(7) == SPXN_EROM);
    assert(spxn_rom_error() == 0xFEu);
    assert(result == SPXF_EOF);
    assert(fake_rom_drained());
}

static void test_readdir_other_carry_is_rom_error(void)
{
    char name[256];

    reset();
    struct rom_step o = { 0 };
    o.addr = ROM_OPENDIR;
    o.out_a = 8;
    fake_rom_expect(o);
    assert(spxf_opendir(path) == 8);

    struct rom_step r = { 0 };
    r.addr = ROM_READDIR;
    r.check_a = 1;
    r.want_a = 8;
    r.carry = 1;
    r.out_a = 0x02;                    /* ENOENT, not EOF */
    fake_rom_expect(r);
    assert(spxf_readdir(8, name) == SPXN_EROM);
    assert(spxn_rom_error() == 0x02u);

    struct rom_step c = { 0 };
    c.addr = ROM_CLOSEDIR;
    c.check_a = 1;
    c.want_a = 8;
    fake_rom_expect(c);
    assert(spxf_closedir(8) == SPXN_OK);
    assert(fake_rom_drained());
}

static void test_file_and_directory_ids_may_match(void)
{
    char byte = 0;
    char name[256];

    reset();
    {
        struct rom_step o = { 0 };
        o.addr = ROM_OPEN;
        o.out_a = 7;
        fake_rom_expect(o);
        assert(spxf_open(path, SPXF_RDONLY, 0) == 7);
    }
    {
        struct rom_step o = { 0 };
        o.addr = ROM_OPENDIR;
        o.out_a = 7;
        fake_rom_expect(o);
        assert(spxf_opendir(path) == 7);
    }
    assert(spxf_open_count() == 2);
    {
        struct rom_step r = { 0 };
        r.addr = ROM_READ;
        r.out_bc = 1;
        fake_rom_expect(r);
        assert(spxf_read(7, &byte, 1) == 1);
    }
    {
        struct rom_step r = { 0 };
        r.addr = ROM_READDIR;
        fake_rom_expect(r);
        assert(spxf_readdir(7, name) == SPXN_OK);
    }
    {
        struct rom_step c = { 0 };
        c.addr = ROM_VCLOSE;
        fake_rom_expect(c);
        assert(spxf_close(7) == SPXN_OK);
        c.addr = ROM_CLOSEDIR;
        fake_rom_expect(c);
        assert(spxf_closedir(7) == SPXN_OK);
    }
    assert(spxf_open_count() == 0);
    assert(fake_rom_drained());
}

static void expect_unlink(const char *p, uint8_t enoent)
{
    struct rom_step s = { 0 };

    s.addr = ROM_UNLINK;
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)p;
    if (enoent) {
        s.carry = 1;
        s.out_a = ROM_ERR_ENOENT;
    }
    fake_rom_expect(s);
}

static void expect_open_temp(const char *p, uint8_t fd)
{
    struct rom_step s = { 0 };

    s.addr = ROM_OPEN;
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)p;
    s.check_de = 1;
    s.want_de = SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC;
    s.check_bc = 1;
    s.want_bc = 0;
    s.out_a = fd;
    fake_rom_expect(s);
}

static void expect_write(uint8_t fd, const void *buf, uint16_t want,
                         uint16_t got)
{
    struct rom_step s = { 0 };

    s.addr = ROM_WRITE;
    s.check_a = 1;
    s.want_a = fd;
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)buf;
    s.check_bc = 1;
    s.want_bc = want;
    s.out_bc = got;
    fake_rom_expect(s);
}

static void expect_close(uint8_t fd, uint8_t carry)
{
    struct rom_step s = { 0 };

    s.addr = ROM_VCLOSE;
    s.check_a = 1;
    s.want_a = fd;
    s.carry = carry;
    fake_rom_expect(s);
}

static void expect_commit(const char *p, uint8_t carry)
{
    struct rom_step s = { 0 };

    s.addr = ROM_CHMOD;
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)p;
    s.check_de = 1;
    s.want_de = SPXF_COMMIT;
    s.carry = carry;
    fake_rom_expect(s);
}

static void expect_rename(const char *src, const char *dst, uint8_t carry)
{
    struct rom_step s = { 0 };

    s.addr = ROM_RENAME;
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)src;
    s.check_de = 1;
    s.want_de = (uint16_t)(uintptr_t)dst;
    s.carry = carry;
    fake_rom_expect(s);
}

static void test_replace_atomic_order_and_registers(void)
{
    static const char dst[] = "/APP.CFG";
    static const char tmp[] = "/APP.CFG~";
    static const uint8_t payload[] = { 'N', 'E', 'W', '1' };

    reset();
    expect_unlink(tmp, 1);
    expect_open_temp(tmp, 4);
    expect_write(4, payload, sizeof payload, sizeof payload);
    expect_close(4, 0);
    expect_commit(tmp, 0);
    expect_rename(tmp, dst, 0);
    assert(spxf_replace_atomic(dst, tmp, payload, sizeof payload) == SPXN_OK);
    assert(spxf_open_count() == 0);
    assert(fake_rom_drained());
}

static void test_replace_atomic_short_writes(void)
{
    static const char dst[] = "/APP.CFG";
    static const char tmp[] = "/APP.CFG~";
    static const uint8_t payload[] = { 'A', 'B', 'C', 'D' };

    reset();
    expect_unlink(tmp, 1);
    expect_open_temp(tmp, 2);
    expect_write(2, payload, 4, 1);
    expect_write(2, payload + 1, 3, 3);
    expect_close(2, 0);
    expect_commit(tmp, 0);
    expect_rename(tmp, dst, 0);
    assert(spxf_replace_atomic(dst, tmp, payload, 4) == SPXN_OK);
    assert(spxf_open_count() == 0);
    assert(fake_rom_drained());
}

static void test_replace_atomic_zero_write_is_protocol_failure(void)
{
    static const char dst[] = "/APP.CFG";
    static const char tmp[] = "/APP.CFG~";
    static const uint8_t payload[] = { 'A', 'B', 'C' };

    reset();
    expect_unlink(tmp, 1);
    expect_open_temp(tmp, 2);
    expect_write(2, payload, sizeof payload, 0);
    expect_close(2, 0);
    expect_unlink(tmp, 0);
    assert(spxf_replace_atomic(dst, tmp, payload, sizeof payload) ==
           SPXN_EPROTO);
    assert(spxf_open_count() == 0);
    assert(fake_rom_drained());
}

static void test_replace_atomic_errors_cleanup_and_restart(void)
{
    static const char dst[] = "/APP.CFG";
    static const char tmp[] = "/APP.CFG~";
    static const uint8_t payload[] = { 'N', 'E', 'W' };

    reset();
    expect_unlink(tmp, 1);
    {
        struct rom_step o = { 0 };
        o.addr = ROM_OPEN;
        o.carry = 1;
        o.out_a = 0x02;
        fake_rom_expect(o);
    }
    assert(spxf_replace_atomic(dst, tmp, payload, sizeof payload) ==
           SPXN_EROM);
    assert(spxf_open_count() == 0);
    assert(fake_rom_drained());

    reset();
    expect_unlink(tmp, 1);
    expect_open_temp(tmp, 3);
    {
        struct rom_step w = { 0 };
        w.addr = ROM_WRITE;
        w.carry = 1;
        w.out_a = 0x03;
        fake_rom_expect(w);
    }
    expect_close(3, 0);
    expect_unlink(tmp, 0);
    assert(spxf_replace_atomic(dst, tmp, payload, sizeof payload) ==
           SPXN_EROM);
    assert(spxf_open_count() == 0);
    assert(fake_rom_drained());

    reset();
    expect_unlink(tmp, 1);
    expect_open_temp(tmp, 3);
    expect_write(3, payload, sizeof payload, sizeof payload);
    expect_close(3, 1);
    expect_unlink(tmp, 0);
    assert(spxf_replace_atomic(dst, tmp, payload, sizeof payload) ==
           SPXN_EROM);
    assert(spxf_open_count() == 0);
    assert(fake_rom_drained());

    reset();
    expect_unlink(tmp, 1);
    expect_open_temp(tmp, 3);
    expect_write(3, payload, sizeof payload, sizeof payload);
    expect_close(3, 0);
    expect_commit(tmp, 1);
    expect_unlink(tmp, 0);
    assert(spxf_replace_atomic(dst, tmp, payload, sizeof payload) ==
           SPXN_EROM);
    assert(spxf_open_count() == 0);
    assert(fake_rom_drained());

    reset();
    expect_unlink(tmp, 1);
    expect_open_temp(tmp, 3);
    expect_write(3, payload, sizeof payload, sizeof payload);
    expect_close(3, 0);
    expect_commit(tmp, 0);
    expect_rename(tmp, dst, 1);
    assert(spxf_replace_atomic(dst, tmp, payload, sizeof payload) ==
           SPXN_EROM);
    assert(spxf_open_count() == 0);
    assert(fake_rom_drained());

    reset();
    {
        struct rom_step u = { 0 };
        u.addr = ROM_UNLINK;
        u.carry = 1;
        u.out_a = ROM_ERR_EIO;
        fake_rom_expect(u);
    }
    assert(spxf_replace_atomic(dst, tmp, payload, sizeof payload) ==
           SPXN_EROM);
    assert(fake_rom_drained());

    reset();
    expect_unlink(tmp, 0);
    expect_open_temp(tmp, 5);
    expect_write(5, payload, sizeof payload, sizeof payload);
    expect_close(5, 0);
    expect_commit(tmp, 0);
    expect_rename(tmp, dst, 0);
    assert(spxf_replace_atomic(dst, tmp, payload, sizeof payload) == SPXN_OK);
    assert(spxf_open_count() == 0);
    assert(fake_rom_drained());
}

static void test_argument_and_namespace_guards(void)
{
    char buf[8];

    reset();
    assert(spxf_select_slot(4) == SPXN_EINVAL);
    assert(spxf_open(0, SPXF_RDONLY, 0) == SPXN_EINVAL);
    assert(spxf_unlink(0) == SPXN_EINVAL);
    assert(spxf_mkdir(0) == SPXN_EINVAL);
    assert(spxf_rmdir(0) == SPXN_EINVAL);
    assert(spxf_rename(0, path) == SPXN_EINVAL);
    assert(spxf_rename(path, 0) == SPXN_EINVAL);
    assert(spxf_replace_atomic(0, path, buf, 1) == SPXN_EINVAL);
    assert(spxf_replace_atomic(path, 0, buf, 1) == SPXN_EINVAL);
    assert(spxf_replace_atomic(path, path, buf, 1) == SPXN_EINVAL);
    assert(spxf_replace_atomic(path, "/T", 0, 1) == SPXN_EINVAL);
    assert(spxf_replace_atomic(path, "/T", buf, 32768u) == SPXN_EINVAL);
    assert(spxf_read(99, buf, 1) == SPXF_EBADF);
    assert(spxf_write(99, buf, 1) == SPXF_EBADF);
    assert(spxf_read(99, buf, 32768u) == SPXN_EINVAL);
    assert(spxf_write(99, buf, 32768u) == SPXN_EINVAL);
    assert(spxf_read(99, 0, 1) == SPXN_EINVAL);
    assert(spxf_seek(99, 0, SPXF_SEEK_SET, 0) == SPXN_EINVAL);
    assert(spxf_seek(99, 0, 3, (uint32_t *)buf) == SPXN_EINVAL);
    assert(spxf_seek(99, 0, SPXF_SEEK_SET, (uint32_t *)buf) == SPXF_EBADF);
    assert(spxf_readdir(99, buf) == SPXF_EBADF);
    assert(spxf_stat(path, 0, (uint8_t *)buf) == SPXN_EINVAL);
    assert(spxf_stat(path, (struct spxf_stat *)buf, 0) == SPXN_EINVAL);

    {
        struct rom_step d = { 0 };
        d.addr = ROM_OPENDIR;
        d.out_a = 12;
        fake_rom_expect(d);
        assert(spxf_opendir(path) == 12);
        assert(spxf_close(12) == SPXF_EBADF);
        assert(spxf_open_count() == 1);
        d.addr = ROM_CLOSEDIR;
        fake_rom_expect(d);
        assert(spxf_closedir(12) == SPXN_OK);
    }
    {
        struct rom_step s = { 0 };
        s.addr = ROM_SETMOUNTPOINT;
        s.check_a = 1;
        s.want_a = 3;
        fake_rom_expect(s);
        assert(spxf_select_slot(3) == SPXN_OK);
    }
    assert(fake_rom_drained());
}

int main(void)
{
    test_open_passes_full_flags_and_mode();
    test_read_uses_de_and_write_uses_hl();
    test_short_write_is_reported();
    test_seek_uses_signed_dehl_and_returns_position();
    test_handle_budget();
    test_close_all_and_unknown_handle();
    test_stat_decodes_size_and_mtime();
    test_mkdir_uses_path_in_hl();
    test_unlink_uses_path_in_hl();
    test_rmdir_uses_path_in_hl();
    test_rename_uses_both_paths();
    test_commit_uses_the_flag();
    test_replace_atomic_order_and_registers();
    test_replace_atomic_short_writes();
    test_replace_atomic_zero_write_is_protocol_failure();
    test_replace_atomic_errors_cleanup_and_restart();
    test_failed_open_takes_no_slot();
    test_directory_calls_use_directory_close();
    test_readdir_eof_is_stable_without_rom_error();
    test_readdir_other_carry_is_rom_error();
    test_file_and_directory_ids_may_match();
    test_argument_and_namespace_guards();

    printf("all storage rules hold\n");
    return 0;
}
