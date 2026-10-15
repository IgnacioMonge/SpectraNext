#include <assert.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>

#include "../spxwifi.h"
#include "fake_rom.h"

static struct {
    uint8_t before;
    struct spxwifi_ap ap;
    uint8_t after;
} guarded;

static struct rom_step operation(uint8_t op)
{
    struct rom_step s = {0};
    s.addr = ROM_SPECTRANEXT;
    s.check_a = 1u;
    s.want_a = op;
    return s;
}

static void all_zero(const void *buffer, size_t length)
{
    const uint8_t *bytes = buffer;
    while (length--) assert(*bytes++ == 0u);
}

static void fill_ap(void *extended)
{
    /* Legacy ROM writes only SSID. Current ROM copies all 71 bytes. */
    all_zero(&guarded.ap, sizeof guarded.ap);
    memset(guarded.ap.ssid, 'S', sizeof guarded.ap.ssid);
    if (extended) {
        static const uint8_t bssid[] = {2u, 3u, 4u, 5u, 6u, 7u};
        memcpy(guarded.ap.bssid, bssid, sizeof bssid);
        guarded.ap.rssi = -73;
    }
}

static void test_scan_counts_and_carry(void)
{
    static const uint8_t counts[] = {0u, 1u, 64u, 255u};
    unsigned i;
    struct rom_step s = operation(1u);
    fake_rom_reset(1);
    for (i = 0u; i < sizeof counts; ++i) {
        s.out_a = counts[i];
        fake_rom_expect(s);
        assert(spxwifi_scan() == (int16_t)counts[i]);
    }
    s.carry = 1u;
    s.out_a = 0xFEu;
    fake_rom_expect(s);
    assert(spxwifi_scan() == SPXN_EROM);
    assert(spxn_rom_error() == 0xFEu);
    assert(fake_rom_drained());
}

static void test_scan_results_and_legacy_metadata(void)
{
    unsigned extended;
    struct rom_step s = operation(2u);
    assert(sizeof(struct spxwifi_ap) == 71u);
    assert(offsetof(struct spxwifi_ap, bssid) == 64u);
    assert(offsetof(struct spxwifi_ap, rssi) == 70u);
    for (extended = 0u; extended != 2u; ++extended) {
        memset(&guarded, 0xA5, sizeof guarded);
        fake_rom_reset(1);
        s.check_bc = s.check_de = 1u;
        s.want_bc = 255u; /* index belongs to ROM, not a cached local count */
        s.want_de = (uint16_t)(uintptr_t)&guarded.ap;
        s.fill = fill_ap;
        s.fill_arg = extended ? &guarded : 0;
        fake_rom_expect(s);
        assert(spxwifi_get_ap(255u, &guarded.ap) == SPXN_OK);
        assert(guarded.before == 0xA5u && guarded.after == 0xA5u);
        assert(guarded.ap.ssid[62] == 'S' && guarded.ap.ssid[63] == '\0');
        if (extended) {
            assert(guarded.ap.bssid[0] == 2u && guarded.ap.bssid[5] == 7u);
            assert(guarded.ap.rssi == -73);
        } else {
            all_zero(guarded.ap.bssid, SPXWIFI_BSSID_SIZE);
            assert(guarded.ap.rssi == 0);
        }
        assert(fake_rom_drained());
    }
    /* A failing ROM can partially fill the result; never publish that data. */
    fake_rom_reset(1);
    s.carry = 1u;
    s.out_a = 2u;
    fake_rom_expect(s);
    assert(spxwifi_get_ap(255u, &guarded.ap) == SPXN_EROM);
    all_zero(&guarded.ap, sizeof guarded.ap);
    assert(spxn_rom_error() == 2u);
    assert(fake_rom_drained());
}

static void test_join_buffers_bssid_and_open_ap(void)
{
    struct spxwifi_credentials credentials = {"test-ap", "secret", {0}};
    struct spxwifi_credentials saved;
    struct rom_step s = operation(3u);
    unsigned i;
    fake_rom_reset(1);
    s.check_bc = s.check_de = s.check_hl = 1u;
    s.want_hl = (uint16_t)(uintptr_t)credentials.ssid;
    s.want_de = (uint16_t)(uintptr_t)credentials.password;
    s.want_bc = 0u;
    saved = credentials;
    fake_rom_expect(s);
    assert(spxwifi_connect(&credentials) == SPXN_OK);
    assert(memcmp(&credentials, &saved, sizeof saved) == 0);

    /* Every BSSID byte matters, including an address whose first byte is 0. */
    for (i = 0u; i < SPXWIFI_BSSID_SIZE; ++i) {
        memset(credentials.bssid, 0, sizeof credentials.bssid);
        credentials.bssid[i] = 1u;
        s.want_bc = (uint16_t)(uintptr_t)credentials.bssid;
        fake_rom_expect(s);
        assert(spxwifi_connect(&credentials) == SPXN_OK);
    }
    memset(&credentials, 0, sizeof credentials);
    memset(credentials.ssid, 'S', sizeof credentials.ssid - 1u);
    s.want_bc = 0u;
    fake_rom_expect(s);
    assert(spxwifi_connect(&credentials) == SPXN_OK); /* open AP, max SSID */
    memset(credentials.password, 'P', sizeof credentials.password - 1u);
    fake_rom_expect(s);
    assert(spxwifi_connect(&credentials) == SPXN_OK); /* last-byte NUL */
    s.carry = 1u;
    s.out_a = 0xF4u;
    fake_rom_expect(s);
    assert(spxwifi_connect(&credentials) == SPXN_EROM);
    assert(spxn_rom_error() == 0xF4u);
    assert(fake_rom_drained());
}

static void test_disconnect_and_argument_guards(void)
{
    struct spxwifi_credentials credentials = {"ap", "", {0}};
    struct rom_step s = operation(4u);
    fake_rom_reset(1);
    fake_rom_expect(s);
    assert(spxwifi_disconnect() == SPXN_OK);
    s.carry = 1u;
    s.out_a = 0xFFu;
    fake_rom_expect(s);
    assert(spxwifi_disconnect() == SPXN_EROM);
    assert(spxn_rom_error() == 0xFFu);
    assert(fake_rom_drained());

    fake_rom_reset(1);
    assert(spxwifi_get_ap(0u, 0) == SPXN_EINVAL);
    assert(spxwifi_connect(0) == SPXN_EINVAL);
    credentials.ssid[0] = '\0';
    assert(spxwifi_connect(&credentials) == SPXN_EINVAL);
    memset(credentials.ssid, 'x', sizeof credentials.ssid);
    assert(spxwifi_connect(&credentials) == SPXN_EINVAL);
    strcpy(credentials.ssid, "ap");
    memset(credentials.password, 'x', sizeof credentials.password);
    assert(spxwifi_connect(&credentials) == SPXN_EINVAL);
    assert(fake_rom_position() == 0);
}

static void test_other_cartridges_never_reach_rom(void)
{
    int16_t detect;
    struct spxwifi_credentials credentials = {"ap", "", {0}};
    for (detect = -1; detect <= 0; ++detect) {
        fake_rom_reset(detect);
        memset(&guarded.ap, 0xA5, sizeof guarded.ap);
        assert(spxwifi_scan() == SPXN_ENOTSUP);
        assert(spxwifi_get_ap(0u, &guarded.ap) == SPXN_ENOTSUP);
        all_zero(&guarded.ap, sizeof guarded.ap);
        assert(spxwifi_connect(&credentials) == SPXN_ENOTSUP);
        assert(spxwifi_disconnect() == SPXN_ENOTSUP);
        assert(fake_rom_position() == 0);
    }
}

int main(void)
{
    test_scan_counts_and_carry();
    test_scan_results_and_legacy_metadata();
    test_join_buffers_bssid_and_open_ap();
    test_disconnect_and_argument_guards();
    test_other_cartridges_never_reach_rom();
    puts("all Wi-Fi management rules hold");
    return 0;
}
