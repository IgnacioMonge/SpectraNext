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

/* XFS UNLINK/MKDIR/RMDIR/RENAME do not select their mount: the driver first
   runs OPENDIR on the same path, and CLOSEDIR if that opened a directory. */
static void expect_prime(const char *p, uint8_t opened)
{
    struct rom_step o = { 0 };
    o.addr = ROM_OPENDIR;
    o.check_hl = 1;
    o.want_hl = (uint16_t)(uintptr_t)p;
    o.carry = (uint8_t)!opened;
    o.out_a = opened ? 9u : 0x02u;
    fake_rom_expect(o);
    if (opened) {
        struct rom_step c = { 0 };
        c.addr = ROM_CLOSEDIR;
        c.check_a = 1;
        c.want_a = 9;
        fake_rom_expect(c);
    }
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

    /* XFS end of file is carry with A = EOF: a zero-byte read, not an error.
       A zero-size request never reaches the ROM. */
    r.carry = 1;
    r.out_a = ROM_ERR_EOF;
    r.out_bc = 0;
    fake_rom_expect(r);
    assert(spxf_read(5, buf, sizeof buf) == 0);
    assert(spxf_read(5, buf, 0u) == 0);
    r.out_a = ROM_ERR_EIO;
    fake_rom_expect(r);
    assert(spxf_read(5, buf, sizeof buf) == SPXN_EROM);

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
    expect_prime(path, 0);
    struct rom_step s = { 0 };
    s.addr = ROM_MKDIR;
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)path;
    fake_rom_expect(s);
    assert(spxf_mkdir(path) == SPXN_OK);

    expect_prime(path, 1);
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
        expect_prime(path, 0);
        struct rom_step s = { 0 };
        s.addr = ROM_UNLINK;
        s.check_hl = 1;
        s.want_hl = (uint16_t)(uintptr_t)path;
        fake_rom_expect(s);
        assert(spxf_unlink(path) == SPXN_OK);
    }
    {
        expect_prime(path, 1);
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
        expect_prime(path, 0);
        struct rom_step s = { 0 };
        s.addr = ROM_RMDIR;
        s.check_hl = 1;
        s.want_hl = (uint16_t)(uintptr_t)path;
        fake_rom_expect(s);
        assert(spxf_rmdir(path) == SPXN_OK);
    }
    {
        expect_prime(path, 1);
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
        expect_prime(path, 0);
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
        expect_prime(path, 0);
        struct rom_step s = { 0 };
        s.addr = ROM_RENAME;
        s.carry = 1;
        s.out_a = 0x02;
        fake_rom_expect(s);
        assert(spxf_rename(path, destination) == SPXN_EROM);
        assert(spxn_rom_error() == 0x02u);
    }
    /* RENAME does not parse a slot prefix on its destination. */
    assert(spxf_rename(path, "3:/X") == SPXN_EINVAL);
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

static void test_all_path_guards_and_rom_limit(void)
{
    struct spxf_stat st;
    uint8_t raw[SPXF_STAT_RAW_SIZE];
    char overlong[257];
    char prefixed[259] = "3:";
    const char *invalid[] = { 0, "", " ", "/A ", "3:", "3: ", "3:/A ",
                             overlong, prefixed };
    unsigned i;

    memset(overlong, 'A', sizeof overlong - 1u);
    overlong[sizeof overlong - 1u] = 0;
    memset(prefixed + 2, 'A', 256u);
    prefixed[258] = 0;
    reset();
    memset(raw, 0xA5, sizeof raw);
    for (i = 0; i < sizeof invalid / sizeof invalid[0]; ++i) {
        const char *p = invalid[i];
        assert(spxf_open(p, SPXF_RDONLY, 0) == SPXN_EINVAL);
        assert(spxf_open_raw(p, SPXF_RDONLY) == SPXN_EINVAL);
        assert(spxf_commit(p) == SPXN_EINVAL);
        assert(spxf_opendir(p) == SPXN_EINVAL);
        assert(spxf_stat(p, &st, raw) == SPXN_EINVAL);
        assert(spxf_unlink(p) == SPXN_EINVAL);
        assert(spxf_mkdir(p) == SPXN_EINVAL);
        assert(spxf_rmdir(p) == SPXN_EINVAL);
        assert(spxf_rename(p, path) == SPXN_EINVAL);
        assert(spxf_rename(path, p) == SPXN_EINVAL);
    }
    assert(raw[0] == 0xA5);       /* invalid STAT also leaves scratch alone */
    assert(spxf_open_count() == 0);
    assert(fake_rom_position() == 0);

    /* 128 effective bytes must also fail, before either rename name mutates. */
    overlong[128] = 0;
    assert(spxf_open(overlong, SPXF_RDONLY, 0) == SPXN_EINVAL);
    assert(spxf_rename(overlong, path) == SPXN_EINVAL);
    assert(spxf_rename(path, overlong) == SPXN_EINVAL);
    prefixed[130] = 0;
    assert(spxf_open(prefixed, SPXF_RDONLY, 0) == SPXN_EINVAL);
    assert(spxf_rename(prefixed, path) == SPXN_EINVAL);
    assert(fake_rom_position() == 0);

    /* Exactly 127 effective bytes reach every public native path operation. */
    overlong[127] = 0;
    for (i = 0; i < 10; ++i) {
        static const uint16_t calls[] = {
            ROM_OPEN, ROM_OPEN, ROM_CHMOD, ROM_OPENDIR, ROM_STAT,
            ROM_UNLINK, ROM_MKDIR, ROM_RMDIR, ROM_RENAME, ROM_RENAME
        };
        struct rom_step s = { 0 };
        if (i >= 5) expect_prime(i == 9 ? path : overlong, 0);
        s.addr = calls[i];
        s.carry = 1;
        fake_rom_expect(s);
        switch (i) {
        case 0: assert(spxf_open(overlong, SPXF_RDONLY, 0) == SPXN_EROM); break;
        case 1: assert(spxf_open_raw(overlong, SPXF_RDONLY) == SPXN_EROM); break;
        case 2: assert(spxf_commit(overlong) == SPXN_EROM); break;
        case 3: assert(spxf_opendir(overlong) == SPXN_EROM); break;
        case 4: assert(spxf_stat(overlong, &st, raw) == SPXN_EROM); break;
        case 5: assert(spxf_unlink(overlong) == SPXN_EROM); break;
        case 6: assert(spxf_mkdir(overlong) == SPXN_EROM); break;
        case 7: assert(spxf_rmdir(overlong) == SPXN_EROM); break;
        case 8: assert(spxf_rename(overlong, path) == SPXN_EROM); break;
        case 9: assert(spxf_rename(path, overlong) == SPXN_EROM); break;
        }
    }
    /* N: is removed by the ROM dispatcher; it does not consume field space. */
    prefixed[129] = 0;
    for (i = 0; i < 9; ++i) {
        static const uint16_t calls[] = {
            ROM_OPEN, ROM_OPEN, ROM_CHMOD, ROM_OPENDIR, ROM_STAT,
            ROM_UNLINK, ROM_MKDIR, ROM_RMDIR, ROM_RENAME
        };
        struct rom_step s = { 0 };
        if (i >= 5) expect_prime(prefixed, 0);
        s.addr = calls[i];
        s.check_hl = 1;
        s.want_hl = (uint16_t)(uintptr_t)prefixed;
        s.carry = 1;
        fake_rom_expect(s);
        switch (i) {
        case 0: assert(spxf_open(prefixed, SPXF_RDONLY, 0) == SPXN_EROM); break;
        case 1: assert(spxf_open_raw(prefixed, SPXF_RDONLY) == SPXN_EROM); break;
        case 2: assert(spxf_commit(prefixed) == SPXN_EROM); break;
        case 3: assert(spxf_opendir(prefixed) == SPXN_EROM); break;
        case 4: assert(spxf_stat(prefixed, &st, raw) == SPXN_EROM); break;
        case 5: assert(spxf_unlink(prefixed) == SPXN_EROM); break;
        case 6: assert(spxf_mkdir(prefixed) == SPXN_EROM); break;
        case 7: assert(spxf_rmdir(prefixed) == SPXN_EROM); break;
        case 8: assert(spxf_rename(prefixed, path) == SPXN_EROM); break;
        }
    }
    assert(spxf_rename(path, prefixed) == SPXN_EINVAL);
    assert(fake_rom_drained());
    reset();

    /* Unary calls retain their safe 255-byte dispatcher limit. */
    memset(overlong, 'A', 255u);
    overlong[255] = 0;
    memset(prefixed + 2, 'A', 254u);
    prefixed[256] = 0;
    assert(spxf_opendir(prefixed) == SPXN_EINVAL);
    prefixed[255] = 0;
    for (i = 0; i < 10; ++i) {
        static const uint16_t calls[] = {
            ROM_OPENDIR, ROM_STAT, ROM_UNLINK, ROM_MKDIR, ROM_RMDIR
        };
        char *p = i < 5 ? overlong : prefixed;
        unsigned operation = i % 5;
        struct rom_step s = { 0 };
        if (operation >= 2) expect_prime(p, 0);
        s.addr = calls[operation];
        s.carry = 1;
        fake_rom_expect(s);
        switch (operation) {
        case 0: assert(spxf_opendir(p) == SPXN_EROM); break;
        case 1: assert(spxf_stat(p, &st, raw) == SPXN_EROM); break;
        case 2: assert(spxf_unlink(p) == SPXN_EROM); break;
        case 3: assert(spxf_mkdir(p) == SPXN_EROM); break;
        case 4: assert(spxf_rmdir(p) == SPXN_EROM); break;
        }
    }
    /* CHMOD's field ends before its mode word: 253 bytes plus NUL. */
    for (i = 0; i < 2; ++i) {
        char *p = i ? prefixed : overlong;
        unsigned offset = i ? 2u : 0u;
        struct rom_step s = { 0 };
        memset(p + offset, 'A', 254u);
        p[offset + 254u] = 0;
        assert(spxf_commit(p) == SPXN_EINVAL);
        p[offset + 253u] = 0;
        s.addr = ROM_CHMOD;
        s.carry = 1;
        fake_rom_expect(s);
        assert(spxf_commit(p) == SPXN_EROM);
    }
    /* Only 0:..3: are parsed: 4: and A: are literal field bytes. */
    for (i = 0; i < 6; ++i) {
        struct rom_step s = { 0 };
        prefixed[0] = i < 5 ? (char)('0' + i) : 'A';
        memset(prefixed + 2, 'A', 127u);
        prefixed[129] = 0;
        if (i >= 4) {
            assert(spxf_open(prefixed, SPXF_RDONLY, 0) == SPXN_EINVAL);
            prefixed[127] = 0;
        }
        s.addr = ROM_OPEN;
        s.carry = 1;
        fake_rom_expect(s);
        assert(spxf_open(prefixed, SPXF_RDONLY, 0) == SPXN_EROM);
    }
    assert(fake_rom_drained());
}

static void test_long_paths_require_positive_tnfs_source(void)
{
    char long_path[257];
    char prefixed[256] = "3:";
    unsigned i;

    reset();
    memset(long_path, 'A', 256u);
    long_path[255] = 0;
    memset(prefixed + 2, 'B', 253u);
    prefixed[255] = 0;

    for (i = 0; i < 4; ++i) {
        char *p = i & 1u ? prefixed : long_path;
        unsigned end = i < 2 ? (i ? 130u : 128u) : 255u;
        struct rom_step s = { 0 };
        p[end] = 0;
        fake_rom_tnfs_path(p);
        s.addr = ROM_OPEN;
        s.check_hl = 1;
        s.want_hl = (uint16_t)(uintptr_t)p;
        s.carry = 1;
        fake_rom_expect(s);
        assert(spxf_open(p, SPXF_RDONLY, 0) == SPXN_EROM);
        fake_rom_expect(s);
        assert(spxf_open_raw(p, SPXF_RDONLY) == SPXN_EROM);
        p[end] = i & 1u ? 'B' : 'A';
    }
    long_path[255] = 0;
    prefixed[255] = 0;
    /* CHMOD also retains the larger bounded TNFS packet path. */
    fake_rom_tnfs_path(long_path);
    for (i = 254; i <= 255; ++i) {
        struct rom_step s = { 0 };
        long_path[i] = 0;
        s.addr = ROM_CHMOD;
        s.carry = 1;
        fake_rom_expect(s);
        assert(spxf_commit(long_path) == SPXN_EROM);
        long_path[i] = 'A';
    }
    long_path[255] = 0;

    for (i = 0; i < 4; ++i) {
        const char *source = i == 1 ? path : i == 3 ? prefixed : long_path;
        const char *destination = i == 0 ? path : long_path;
        struct rom_step s = { 0 };
        /* Even a long destination uses its source's provider. */
        fake_rom_tnfs_path(source);
        expect_prime(source, 0);
        s.addr = ROM_RENAME;
        s.check_hl = 1;
        s.want_hl = (uint16_t)(uintptr_t)source;
        s.check_de = 1;
        s.want_de = (uint16_t)(uintptr_t)destination;
        s.carry = 1;
        fake_rom_expect(s);
        assert(spxf_rename(source, destination) == SPXN_EROM);
    }
    assert(fake_rom_drained());
    reset();

    /* Positive provider identification never relaxes syntax or total size. */
    fake_rom_tnfs_path(long_path);
    /* A TNFS destination cannot authorize a long name on another source mount. */
    assert(spxf_rename(path, long_path) == SPXN_EINVAL);
    long_path[254] = ' ';
    assert(spxf_open(long_path, SPXF_RDONLY, 0) == SPXN_EINVAL);
    assert(spxf_commit(long_path) == SPXN_EINVAL);
    assert(spxf_rename(long_path, path) == SPXN_EINVAL);
    assert(spxf_rename(path, long_path) == SPXN_EINVAL);
    long_path[254] = 'A';
    long_path[255] = 'A';
    long_path[256] = 0;
    assert(spxf_open(long_path, SPXF_RDONLY, 0) == SPXN_EINVAL);
    assert(spxf_commit(long_path) == SPXN_EINVAL);
    assert(spxf_rename(long_path, path) == SPXN_EINVAL);
    assert(spxf_rename(path, long_path) == SPXN_EINVAL);
    long_path[255] = 0;
    assert(spxf_rename(long_path, "") == SPXN_EINVAL);
    assert(spxf_rename("", long_path) == SPXN_EINVAL);
    assert(spxf_rename(long_path, prefixed) == SPXN_EINVAL);
    assert(fake_rom_position() == 0);

    /* Short paths work without a matching provider proof. */
    {
        struct rom_step s = { 0 };
        s.addr = ROM_OPEN;
        s.carry = 1;
        fake_rom_expect(s);
        assert(spxf_open(path, SPXF_RDONLY, 0) == SPXN_EROM);
    }
    fake_rom_tnfs_path(0);
    assert(spxf_open(long_path, SPXF_RDONLY, 0) == SPXN_EINVAL);
    assert(spxf_commit(long_path) == SPXN_EINVAL);
    assert(spxf_rename(long_path, path) == SPXN_EINVAL);
    assert(spxf_rename(path, long_path) == SPXN_EINVAL);
    assert(fake_rom_drained());
}

static void test_argument_and_namespace_guards(void)
{
    char buf[8];

    reset();
    assert(spxf_select_slot(4) == SPXN_EINVAL);
    assert(spxf_open(0, SPXF_RDONLY, 0) == SPXN_EINVAL);
    assert(spxf_unlink(0) == SPXN_EINVAL);
    assert(spxf_unlink("") == SPXN_EINVAL);
    assert(spxf_unlink("/A ") == SPXN_EINVAL);   /* ROM trims spaces unbounded */
    assert(spxf_rename(path, "") == SPXN_EINVAL);
    assert(spxf_mkdir(0) == SPXN_EINVAL);
    assert(spxf_rmdir(0) == SPXN_EINVAL);
    assert(spxf_rename(0, path) == SPXN_EINVAL);
    assert(spxf_rename(path, 0) == SPXN_EINVAL);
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
    test_failed_open_takes_no_slot();
    test_directory_calls_use_directory_close();
    test_readdir_eof_is_stable_without_rom_error();
    test_readdir_other_carry_is_rom_error();
    test_file_and_directory_ids_may_match();
    test_all_path_guards_and_rom_limit();
    test_long_paths_require_positive_tnfs_source();
    test_argument_and_namespace_guards();

    printf("all storage rules hold\n");
    return 0;
}
