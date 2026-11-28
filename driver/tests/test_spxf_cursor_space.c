#include <assert.h>
#include <stdio.h>
#include "../spxf.h"
#include "fake_rom.h"

/* The mapped dispatch routine itself runs in test_spxf_space_rom.py. */
void spxf_space_dispatch(void) {}

static void test_space(void)
{
    uint32_t kib = 23;
    struct rom_step s = {0};
    fake_rom_reset(1);
    assert(spxf_space(4, SPXF_SPACE_TOTAL, &kib) == SPXN_EINVAL);
    assert(spxf_space(3, 2, &kib) == SPXN_EINVAL);
    assert(spxf_space(3, SPXF_SPACE_FREE, 0) == SPXN_EINVAL);
    s.addr = (uint16_t)(uintptr_t)spxf_space_dispatch;
    s.check_a = s.check_bc = 1;
    s.want_a = 3;
    s.want_bc = ROM_SIZE;
    s.zero = 1;
    fake_rom_expect(s);
    assert(spxf_space(3, SPXF_SPACE_TOTAL, &kib) == SPXN_ENOTSUP && kib == 23);
    s.zero = 0;
    s.out_de = 0x1234;
    s.out_hl = 0x5678;
    fake_rom_expect(s);
    assert(spxf_space(3, SPXF_SPACE_TOTAL, &kib) == SPXN_OK && kib == 0x12345678UL);
    s.want_bc = ROM_FREE;
    s.out_a = 0x23;
    s.carry = 1;
    fake_rom_expect(s);
    assert(spxf_space(3, SPXF_SPACE_FREE, &kib) == SPXN_EROM && kib == 0x12345678UL);
    assert(spxn_rom_error() == 0x23);
    s.carry = 0;
    s.out_de = s.out_hl = 0;
    fake_rom_expect(s);
    assert(spxf_space(3, SPXF_SPACE_FREE, &kib) == SPXN_OK && kib == 0);
    assert(fake_rom_drained());
}

static void test_cursor(void)
{
    struct spxf_dirpos pos;
    struct rom_step s = {0};
    fake_rom_reset(1);
    assert(spxf_telldir(9, 0) == SPXN_EINVAL);
    assert(spxf_seekdir(9, 0) == SPXN_EINVAL);
    s.addr = ROM_OPEN;
    s.out_a = 9;
    fake_rom_expect(s);
    assert(spxf_open("/A", SPXF_RDONLY, 0) == 9);
    assert(spxf_telldir(9, &pos) == SPXF_EBADF);
    s.addr = ROM_OPENDIR;
    fake_rom_expect(s);
    assert(spxf_opendir("/") == 9);
    s.addr = ROM_READDIR;
    s.check_a = s.check_hl = s.check_de = s.check_bc = 1;
    s.want_a = 9;
    s.want_hl = (uint16_t)(uintptr_t)&pos;
    fake_rom_expect(s);
    assert(spxf_telldir(9, &pos) == SPXN_OK);
    s.want_bc = 1;
    fake_rom_expect(s);
    assert(spxf_seekdir(9, &pos) == SPXN_OK);
    s.carry = 1;
    s.out_a = ROM_ERR_EOF;
    fake_rom_expect(s);
    assert(spxf_seekdir(9, &pos) == SPXN_EROM && spxn_rom_error() == ROM_ERR_EOF);
    s = (struct rom_step){0};
    s.addr = ROM_CLOSEDIR;
    fake_rom_expect(s);
    assert(spxf_closedir(9) == SPXN_OK);
    assert(spxf_seekdir(9, &pos) == SPXF_EBADF);
    s.addr = ROM_VCLOSE;
    fake_rom_expect(s);
    assert(spxf_close(9) == SPXN_OK);
    assert(fake_rom_drained());
}

int main(void)
{
    test_cursor();
    test_space();
    puts("directory cursor and capacity API: PASS");
    return 0;
}
