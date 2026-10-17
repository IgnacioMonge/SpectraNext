#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../spxinfo.h"
#include "fake_rom.h"

#ifndef SPXINFO_STRING_ONLY
static struct spxinfo *fill_target;

static void fill_info(void *unused)
{
    (void)unused;
    strcpy(fill_target->text, "Build: 0.8-test");
}

static char version[SPXINFO_VERSION_SIZE];

static void fill_version(void *unused)
{
    (void)unused;
    memset(version, 'x', sizeof version);
    memcpy(version, "1.1-88b77c01", sizeof "1.1-88b77c01");
}

static void test_version_contract(void)
{
    struct rom_step s = { 0 };

    fake_rom_reset(1);
    s.addr = ROM_SPECTRANEXT;
    s.check_a = 1;
    s.want_a = 15u;
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)version;
    s.fill = fill_version;
    fake_rom_expect(s);
    assert(spxinfo_version(version) == SPXN_OK);
    assert(strcmp(version, "1.1-88b77c01") == 0);
    assert(version[SPXINFO_VERSION_SIZE - 1u] == '\0');
    assert(fake_rom_drained());

    /* Firmware 0.8 answers operation 15 with carry and leaves A at 15. */
    memset(version, 'x', sizeof version);
    fake_rom_reset(1);
    s.fill = 0;
    s.out_a = 15u;
    s.carry = 1u;
    fake_rom_expect(s);
    assert(spxinfo_version(version) == SPXN_ENOTSUP);
    assert(version[0] == '\0');
    assert(fake_rom_drained());

    fake_rom_reset(0);
    assert(spxinfo_version(version) == SPXN_ENOTSUP);
    assert(fake_rom_position() == 0);
    fake_rom_reset(1);
    assert(spxinfo_version(0) == SPXN_EINVAL);
    assert(fake_rom_position() == 0);
}

#endif

static char name[SPXINFO_STRING_SIZE];

/* An empty peer name falls back to the peer serial (up to 64 characters). */
static const char serial64[] =
    "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";

static void fill_name(void *text)
{
    assert(strlen((const char *)text) < sizeof name);
    memcpy(name, text, strlen((const char *)text) + 1u);
}

static void test_string_contract(void)
{
    struct rom_step s = { 0 };

    /* Firmware 1.2: C = ID, B = capacity with NUL, HL = caller buffer. */
    memset(name, 'x', sizeof name);
    fake_rom_reset(1);
    s.addr = ROM_SPECTRANEXT;
    s.check_a = 1;
    s.want_a = 21u;
    s.check_bc = 1;
    s.want_bc = (uint16_t)((SPXINFO_STRING_SIZE << 8) |
                           SPXINFO_STRING_MATCH_PEER_NAME);
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)name;
    s.fill = fill_name;
    s.fill_arg = (void *)serial64;
    fake_rom_expect(s);
    assert(spxinfo_string(SPXINFO_STRING_MATCH_PEER_NAME, name,
                          SPXINFO_STRING_SIZE) == SPXN_OK);
    assert(strcmp(name, serial64) == 0);
    assert(name[SPXINFO_STRING_SIZE - 1u] == '\0');
    assert(fake_rom_drained());

    /* Carry after a truncated copy, or from firmware without operation 21
       (A = 1, buffer untouched), always leaves an empty string. */
    memset(name, 'x', sizeof name);
    fake_rom_reset(1);
    s.fill_arg = (void *)"TRUNCATED";
    s.out_a = 1u;
    s.carry = 1u;
    fake_rom_expect(s);
    assert(spxinfo_string(SPXINFO_STRING_MATCH_PEER_NAME, name,
                          SPXINFO_STRING_SIZE) == SPXN_EROM);
    assert(spxn_rom_error() == 1u);
    assert(name[0] == '\0');
    assert(fake_rom_drained());

    memset(name, 'x', sizeof name);
    fake_rom_reset(1);
    s.fill = 0;
    fake_rom_expect(s);
    assert(spxinfo_string(SPXINFO_STRING_MATCH_PEER_NAME, name,
                          SPXINFO_STRING_SIZE) == SPXN_EROM);
    assert(name[0] == '\0');
    assert(fake_rom_drained());

    fake_rom_reset(1);
    assert(spxinfo_string(SPXINFO_STRING_SERIAL, 0, 1u) == SPXN_EINVAL);
    assert(spxinfo_string(SPXINFO_STRING_SERIAL, name, 0u) == SPXN_EINVAL);
    assert(fake_rom_position() == 0);
    fake_rom_reset(0);
    assert(spxinfo_string(SPXINFO_STRING_SERIAL, name, 1u) == SPXN_ENOTSUP);
    assert(fake_rom_position() == 0);
}

#ifndef SPXINFO_STRING_ONLY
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

static void test_empty_message_is_valid(void)
{
    struct spxinfo info;
    struct rom_step s = { 0 };

    memset(&info, 0xA5, sizeof info);
    fake_rom_reset(1);
    s.addr = ROM_SPECTRANEXT;
    s.check_a = 1;
    s.want_a = 7u;
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)info.text;
    s.out_a = 0u;
    fake_rom_expect(s);
    assert(spxinfo_read(&info) == SPXN_OK);
    assert(info.status == 0u);
    assert(info.text[0] == '\0');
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

#endif

int main(void)
{
#ifndef SPXINFO_STRING_ONLY
    test_info_contract();
    test_empty_message_is_valid();
    test_guards_and_rom_error();
    test_version_contract();
#endif
    test_string_contract();
    puts("all controller info rules hold");
    return 0;
}
