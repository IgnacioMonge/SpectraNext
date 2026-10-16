/* Host verdicts for info-proof: firmware 1.2 or later must serve the local
   operation 21 strings; peer strings may be absent without a match. */

#include <assert.h>
#include <stdio.h>
#include <string.h>

#define main info_proof_main
#include "../info_proof/main.c"
#undef main

#include "fake_rom.h"

void con_putc(uint8_t c) { (void)c; }

static const char *firmware;

static void fill_version(void *unused)
{
    (void)unused;
    strcpy(version, firmware);
}

static void fill_text(void *unused)
{
    (void)unused;
    strcpy(string, "X");
}

static void op(uint8_t command, uint8_t carry, void (*fill)(void *))
{
    struct rom_step s = {0};

    s.addr = ROM_SPECTRANEXT;
    s.check_a = 1u;
    s.want_a = command;
    s.carry = carry;
    s.out_a = carry ? 1u : 0u;
    s.fill = fill;
    fake_rom_expect(s);
}

/* firmware NULL is a controller before 1.0. local serves IDs 0-2; the peer
   IDs 3-5 always fail, as with no established match. */
static int run(const char *version_text, uint8_t local)
{
    uint8_t id;

    firmware = version_text;
    fake_rom_reset(1);
    op(7u, 0u, 0);
    op(15u, version_text ? 0u : 1u, version_text ? fill_version : 0);
    for (id = 0u; id < 6u; ++id) {
        uint8_t ok = (uint8_t)(local && id <= SPXINFO_STRING_MATCH_NAME);
        op(21u, (uint8_t)!ok, ok ? fill_text : 0);
    }
    return info_proof_main();
}

int main(void)
{
    assert(run("1.2-c11ebaa1", 1u) == 0);
    assert(run("1.2-c11ebaa1", 0u) == 1);
    assert(run("1.10-test", 0u) == 1);
    assert(run("2.0-test", 0u) == 1);
    assert(run("1.1-88b77c01", 0u) == 0);
    assert(run("1.0-35711222", 0u) == 0);
    assert(run(0, 0u) == 0);
    puts("info proof verdicts hold");
    return 0;
}
