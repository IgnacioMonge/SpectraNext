/* Host gates for the proof-only listener identity seam. */

#include "fake_rom.h"
#include "../accept_proof/accept_logic.h"
#include "../accept_proof/accept_probe.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static void expect(uint16_t addr, uint8_t out_a, uint8_t check_a, uint8_t want_a)
{
    struct rom_step step = { 0 };
    step.addr = addr;
    step.out_a = out_a;
    step.check_a = check_a;
    step.want_a = want_a;
    fake_rom_expect(step);
}

static void test_production_listen_exposes_exact_fd(void)
{
    fake_rom_reset(1);
    expect(ROM_SOCKET, 0xA5, 0, 0);
    expect(ROM_BIND, 0, 1, 0xA5);
    expect(ROM_LISTEN, 0, 1, 0xA5);

    assert(spxn_listen(2000) == SPXN_OK);
    assert(spxn_proof_listen_fd() == 0xA5);

    /* Production ACCEPT remains a zero-I/O refusal. */
    assert(spxn_accept() == SPXN_ENOTSUP);
    assert(fake_rom_drained());
}

static void test_unique_listen_bank_is_selected(void)
{
    uint8_t dump[SPXN_ACCEPT_DUMP_SIZE] = { 0 };
    uint8_t page = 0;

    dump[2u * 4u + 3u] = SPXN_ACCEPT_LISTEN_SR;
    assert(spxn_accept_find_listener(dump, &page) == 1);
    assert(page == 0x16);
}

static void test_ambiguous_or_missing_listener_is_rejected(void)
{
    uint8_t dump[SPXN_ACCEPT_DUMP_SIZE] = { 0 };
    uint8_t page = 0;

    assert(spxn_accept_find_listener(dump, &page) == 0);
    assert(page == 0xFF);

    dump[3] = SPXN_ACCEPT_LISTEN_SR;
    dump[7] = SPXN_ACCEPT_LISTEN_SR;
    assert(spxn_accept_find_listener(dump, &page) == 2);
    assert(page == 0xFF);
}

int main(void)
{
    test_production_listen_exposes_exact_fd();
    test_unique_listen_bank_is_selected();
    test_ambiguous_or_missing_listener_is_rejected();
    printf("accept proof host gates hold\n");
    return 0;
}
