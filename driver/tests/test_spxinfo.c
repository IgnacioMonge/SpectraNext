#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../spxinfo.h"
#include "fake_rom.h"

static struct spxinfo *fill_target;

static void fill_info(void *unused)
{
    (void)unused;
    strcpy(fill_target->text, "Build: 0.8-test");
}

static void test_info_contract(void)
{
    struct spxinfo info;
    struct rom_step s = { 0 };

    memset(&info, 0xA5, sizeof info);
    fill_target = &info;
    fake_rom_reset(1);
    s.addr = ROM_SPECTRANEXT;
    s.check_a = 1;
    s.want_a = 7u;
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)info.text;
    s.out_a = 42u;
    s.fill = fill_info;
    fake_rom_expect(s);

    assert(spxinfo_read(&info) == SPXN_OK);
    assert(info.status == 42u);
    assert(strcmp(info.text, "Build: 0.8-test") == 0);
    assert(info.text[SPXINFO_TEXT_SIZE - 1u] == '\0');
    assert(fake_rom_drained());
}

static void test_guards_and_rom_error(void)
{
    struct spxinfo info;
    struct rom_step s = { 0 };

    fake_rom_reset(0);
    assert(spxinfo_read(&info) == SPXN_ENOTSUP);
    assert(fake_rom_position() == 0);

    fake_rom_reset(1);
    assert(spxinfo_read(0) == SPXN_EINVAL);
    assert(fake_rom_position() == 0);

    memset(&info, 0xA5, sizeof info);
    fake_rom_reset(1);
    s.addr = ROM_SPECTRANEXT;
    s.check_a = 1;
    s.want_a = 7u;
    s.out_a = 0xFEu;
    s.carry = 1u;
    fake_rom_expect(s);
    assert(spxinfo_read(&info) == SPXN_EROM);
    assert(spxn_rom_error() == 0xFEu);
    assert(info.text[0] == '\0');
    assert(info.text[SPXINFO_TEXT_SIZE - 1u] == '\0');
    assert(fake_rom_drained());
}

int main(void)
{
    test_info_contract();
    test_guards_and_rom_error();
    puts("all controller info rules hold");
    return 0;
}
