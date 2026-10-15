/* Default: read-only scan. SPXWIFI_PROOF_JOIN opts into a test AP round trip. */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "spxwifi.h"
#include "spxn_rom.h"

#ifdef SPXWIFI_PROOF_JOIN
#include "wifi_proof_config.h"
#endif

extern void con_putc(uint8_t c) SPXN_FASTCALL;

static struct {
    uint8_t before;
    struct spxwifi_ap ap;
    uint8_t after;
} guarded;

static void say(const char *text)
{
    printf("%s\n", text);
    while (*text) con_putc((uint8_t)*text++);
    con_putc('\n');
}

static int fail(const char *stage)
{
    say("FAIL WIFI");
    say(stage);
    return 1;
}

#ifdef SPXWIFI_PROOF_JOIN
static uint8_t status_ip[4];

/* Bound polls after a ROM call returns, not the ROM's own blocking latency. */
static uint8_t wait_state(uint8_t wanted)
{
#ifdef SPXN_HOST
    uint16_t frames = 3u;
#else
    uint16_t frames = 750u;
#endif
    while (frames--) {
        spxn_regs.a = 0u;
        spxn_regs.de = (uint16_t)(uintptr_t)status_ip;
        if (spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY) return 0u;
        if ((uint8_t)(spxn_regs.bc >> 8) == 2u &&
            (uint8_t)spxn_regs.bc == wanted &&
            (wanted != SPXWIFI_STATE_IP_OBTAINED ||
             (status_ip[0] | status_ip[1] | status_ip[2] | status_ip[3]) != 0u))
            return 1u;
#ifndef SPXN_HOST
        {
            volatile uint8_t *clock = (volatile uint8_t *)0x5C78;
            uint8_t frame = *clock;
            while (*clock == frame) { }
        }
#endif
    }
    return 0u;
}

static int join_round_trip(void)
{
    /* This opt-in TAP owns the radio, but no sockets or VFS handles. */
    if (spxwifi_disconnect() != SPXN_OK) return fail("INITIAL DISCONNECT");
    if (!wait_state(SPXWIFI_STATE_DISCONNECTED)) return fail("WAIT DISCONNECTED");
    if (spxwifi_connect(&wifi_proof_credentials) != SPXN_OK) {
        (void)spxwifi_disconnect();
        return fail("CONNECT REQUEST");
    }
    if (!wait_state(SPXWIFI_STATE_IP_OBTAINED)) {
        (void)spxwifi_disconnect();
        return fail("WAIT IP");
    }
    say("OK WIFI IP OBTAINED");
    if (spxwifi_disconnect() != SPXN_OK) return fail("FINAL DISCONNECT");
    if (!wait_state(SPXWIFI_STATE_DISCONNECTED)) return fail("FINAL STATE");
    say("PASS WIFI JOIN/DISCONNECT");
    return 0;
}
#endif

int main(void)
{
    int16_t count;
    uint16_t index;
    char line[96];

    say("SPXWIFI SCAN PROOF");
    count = spxwifi_scan();
    if (count < 0) return fail("SCAN");
    sprintf(line, "NETWORKS %u", (unsigned)count);
    say(line);
    for (index = 0u; index < (uint16_t)count; ++index) {
        guarded.before = 0xA5u;
        guarded.after = 0x5Au;
        if (spxwifi_get_ap((uint8_t)index, &guarded.ap) != SPXN_OK)
            return fail("AP RESULT");
        if (guarded.before != 0xA5u || guarded.after != 0x5Au ||
            guarded.ap.ssid[SPXWIFI_SSID_SIZE - 1u] != '\0')
            return fail("AP BOUNDS");
        sprintf(line, "AP %u RSSI %d BSSID %02X:%02X:%02X:%02X:%02X:%02X",
                (unsigned)index, (int)guarded.ap.rssi,
                (unsigned)guarded.ap.bssid[0], (unsigned)guarded.ap.bssid[1],
                (unsigned)guarded.ap.bssid[2], (unsigned)guarded.ap.bssid[3],
                (unsigned)guarded.ap.bssid[4], (unsigned)guarded.ap.bssid[5]);
        say(line);
    }
#ifdef SPXWIFI_PROOF_JOIN
    return join_round_trip();
#else
    say("PASS WIFI SCAN");
    return 0;
#endif
}
