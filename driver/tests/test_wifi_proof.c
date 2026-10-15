#include <assert.h>
#include <stdio.h>
#include <string.h>

#define main wifi_proof_main
#include "../wifi_proof/main.c"
#undef main

#include "fake_rom.h"

void con_putc(uint8_t c) { (void)c; }

static struct rom_step op(uint8_t command)
{
    struct rom_step s = {0};
    s.addr = ROM_SPECTRANEXT;
    s.check_a = 1u;
    s.want_a = command;
    return s;
}

static void scan(uint8_t count)
{
    struct rom_step s = op(1u);
    s.out_a = count;
    fake_rom_expect(s);
}

static void ap(void *corrupt_guard)
{
    strcpy(guarded.ap.ssid, "scripted-ap");
    if (corrupt_guard) guarded.after = 0u;
}

#ifdef SPXWIFI_PROOF_JOIN
static void fill_ip(void *unused)
{
    (void)unused;
    status_ip[0] = 127u;
    status_ip[1] = status_ip[2] = 0u;
    status_ip[3] = 1u;
}

static void state(uint8_t wifi, uint8_t with_ip)
{
    struct rom_step s = op(0u);
    memset(status_ip, 0, sizeof status_ip);
    s.check_de = 1u;
    s.want_de = (uint16_t)(uintptr_t)status_ip;
    s.out_bc = (uint16_t)(0x0200u | wifi);
    if (with_ip) s.fill = fill_ip;
    fake_rom_expect(s);
}

static void begin_join(uint8_t reject)
{
    struct rom_step s;
    scan(0u);
    fake_rom_expect(op(4u));
    state(SPXWIFI_STATE_DISCONNECTED, 0u);
    s = op(3u);
    s.check_hl = s.check_de = s.check_bc = 1u;
    s.want_hl = (uint16_t)(uintptr_t)wifi_proof_credentials.ssid;
    s.want_de = (uint16_t)(uintptr_t)wifi_proof_credentials.password;
    s.want_bc = (uint16_t)(uintptr_t)wifi_proof_credentials.bssid;
    s.carry = reject;
    fake_rom_expect(s);
}
#endif

int main(void)
{
    struct rom_step s;

    fake_rom_reset(1);
    s = op(1u);
    s.carry = 1u;
    fake_rom_expect(s);
    assert(wifi_proof_main() == 1);
    assert(fake_rom_drained());

    fake_rom_reset(1);
    scan(1u);
    s = op(2u);
    s.carry = 1u;
    fake_rom_expect(s);
    assert(wifi_proof_main() == 1);
    assert(fake_rom_drained());

    fake_rom_reset(1);
    scan(1u);
    s.carry = 0u;
    s.fill = ap;
    s.fill_arg = &guarded;
    fake_rom_expect(s);
    assert(wifi_proof_main() == 1); /* canary corruption cannot yield PASS */
    assert(fake_rom_drained());

#ifdef SPXWIFI_PROOF_JOIN
    fake_rom_reset(1);
    begin_join(0u);
    state(SPXWIFI_STATE_ASSOCIATED, 0u);
    state(SPXWIFI_STATE_IP_OBTAINED, 1u);
    fake_rom_expect(op(4u));
    state(SPXWIFI_STATE_DISCONNECTED, 0u);
    assert(wifi_proof_main() == 0);
    assert(fake_rom_drained());

    /* Request acceptance and association without DHCP are not success. */
    fake_rom_reset(1);
    begin_join(0u);
    state(SPXWIFI_STATE_ASSOCIATED, 0u);
    state(SPXWIFI_STATE_IP_OBTAINED, 0u);
    state(SPXWIFI_STATE_IP_OBTAINED, 0u);
    fake_rom_expect(op(4u)); /* timeout cleanup */
    assert(wifi_proof_main() == 1);
    assert(fake_rom_drained());

    fake_rom_reset(1);
    begin_join(0u);
    s = op(0u);
    s.carry = 1u;
    fake_rom_expect(s);
    fake_rom_expect(op(4u));
    assert(wifi_proof_main() == 1);
    assert(fake_rom_drained());

    fake_rom_reset(1);
    begin_join(0u);
    state(SPXWIFI_STATE_IP_OBTAINED, 1u);
    s = op(4u);
    s.carry = 1u;
    fake_rom_expect(s);
    assert(wifi_proof_main() == 1);
    assert(fake_rom_drained());

    fake_rom_reset(1);
    scan(0u);
    s = op(4u);
    s.carry = 1u;
    fake_rom_expect(s);
    assert(wifi_proof_main() == 1); /* no join after a failed initial disconnect */
    assert(fake_rom_drained());

    fake_rom_reset(1);
    begin_join(1u);
    fake_rom_expect(op(4u)); /* rejected request also cleans up */
    assert(wifi_proof_main() == 1);
    assert(fake_rom_drained());

    fake_rom_reset(1);
    begin_join(0u);
    state(SPXWIFI_STATE_IP_OBTAINED, 1u);
    fake_rom_expect(op(4u));
    state(SPXWIFI_STATE_ASSOCIATED, 0u);
    state(SPXWIFI_STATE_ASSOCIATED, 0u);
    state(SPXWIFI_STATE_ASSOCIATED, 0u);
    assert(wifi_proof_main() == 1); /* disconnect acceptance is not final state */
    assert(fake_rom_drained());
#else
    fake_rom_reset(1);
    scan(0u);
    assert(wifi_proof_main() == 0); /* no APs is valid; no join or disconnect */
    assert(fake_rom_drained());

    fake_rom_reset(1);
    scan(1u);
    s = op(2u);
    s.fill = ap;
    fake_rom_expect(s);
    assert(wifi_proof_main() == 0);
    assert(fake_rom_drained());
#endif
    puts("all Wi-Fi proof verdicts hold");
    return 0;
}
