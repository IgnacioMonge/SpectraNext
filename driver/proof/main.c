/* Proof TAP for the Spectranext comms backend.
 *
 * Runs the checklist in docs/driver.md and reports over the network,
 * because on hardware there is no console to read: the report channel is
 * itself a test of the driver. tools/proof_collector.py is the peer.
 *
 * Two phases, one connection at a time, because the driver serves one:
 *   A  connect out, send the local results, close
 *   B  listen, snapshot emulated W5100 state before/during a live peer,
 *      write the snapshots to TNFS, and stop without CLOSE or ACCEPT
 *
 * Every line also goes to the screen and to the cart console ($043B), so
 * a run can be watched without the PC.
 */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "proof_net.h"
#include "rom_diag.h"
#include "spxn.h"
#include "spxn_stream.h"
#include "spxf.h"

/* The machine running tools/proof_collector.py. tools/dev.py, or the Makefile
   when called directly, supplies its current LAN address as four numeric
   defines. Stringizing the octets avoids shell-dependent quoting of a C
   string. */
#define SPXN_STRING_INNER(value) #value
#define SPXN_STRING(value) SPXN_STRING_INNER(value)
#define COLLECTOR                                 \
    SPXN_STRING(SPXN_COLLECTOR_A) "."             \
    SPXN_STRING(SPXN_COLLECTOR_B) "."             \
    SPXN_STRING(SPXN_COLLECTOR_C) "."             \
    SPXN_STRING(SPXN_COLLECTOR_D)
#define COLLECTOR_PORT 2000
#ifndef SPXN_LISTEN_PORT
#define SPXN_LISTEN_PORT 2000
#endif
/* Nothing listens here, but the firewall must still let it through:
   an allowed-but-closed port answers with a reset, while a dropped SYN
   stalls inside the ROM's blocking CONNECT. Open 2000-2001. */
#define DEAD_PORT 2001

extern void con_putc(uint8_t c) __z88dk_fastcall;
static uint8_t ip4[4];
static char report[1500];
static uint16_t report_len;
static uint8_t failures;

/* ------------------------------------------------------------------ */

static void say(const char *s)
{
    uint16_t i = 0;

    printf("%s\n", s);
    while (s[i]) con_putc((uint8_t)s[i++]);
    con_putc('\n');

    if (report_len + i + 1 < sizeof report) {
        memcpy(report + report_len, s, i);
        report_len = (uint16_t)(report_len + i);
        report[report_len++] = '\n';
    }
}

static void check(uint8_t ok, const char *what)
{
    char line[64];

    strcpy(line, ok ? "PASS " : "FAIL ");
    strncat(line, what, sizeof line - 6);

    if (!ok) failures++;
    say(line);
}

void spxn_send_idle(void)
{
    /* The proof has no product frame loop. Keep the retry bounded by the
       helper's zero-send budget without pulling another runtime into TAP. */
}

/* Polls until one of `wanted` shows up, or gives up. Rounds of a 16-bit
   counter, because the peer can take seconds to knock: the collector
   waits ten seconds and then retries every 1.5 seconds. */
static int16_t wait_for(uint8_t wanted, uint8_t rounds)
{
    while (rounds--) {
        uint16_t patience = 60000u;
        while (patience--) {
            int16_t f = spxn_poll();
            if (f < 0) return f;
            if (f > 0 && (f & wanted)) return f;
            if (f > 0 && (f & SPXN_POLLNVAL)) return f;
        }
    }
    return 0;
}

/* spxn_rom_dump is deliberately proof-only. It observes the emulated W5100
   register banks without issuing ACCEPT or altering the fd map. */
static void report_socket_state(const char *tag, const uint8_t *raw)
{
    char line[64];
    uint8_t i;

    for (i = 0; i < 4; ++i) {
        uint8_t off = (uint8_t)(i * 4);
        sprintf(line, "DUMP %s S%u MR%02X CR%02X IR%02X SR%02X",
                tag, (unsigned)i,
                (unsigned)raw[off], (unsigned)raw[off + 1],
                (unsigned)raw[off + 2], (unsigned)raw[off + 3]);
        say(line);
    }
    sprintf(line, "DUMP %s FDS %02X %02X %02X %02X %02X",
            tag,
            (unsigned)raw[16], (unsigned)raw[17], (unsigned)raw[18],
            (unsigned)raw[19], (unsigned)raw[20]);
    say(line);
}

/* ------------------------------------------------------------------ */

static void local_checks(void)
{
    char buf[8];

    {
        uint16_t probe = spxn_rom_probe();
        char line[48];
        sprintf(line, "INFO ctrlreg probe %04X detect %d", probe, spxn_detect());
        say(line);
    }
    check(spxn_detect() == 1, "detect is Spectranext");

    /* Nothing is open, so every stream call must refuse without
       touching the ROM. */
    check(spxn_send("x", 1) == SPXN_EBADSTATE, "send while closed refused");
    check(spxn_recv(buf, sizeof buf) == SPXN_EBADSTATE, "recv while closed refused");
    check(spxn_poll() == SPXN_EBADSTATE, "poll while closed refused");
    check(spxn_accept() == SPXN_EBADSTATE, "accept while closed refused");

    spxn_close();
    spxn_close();
    check(1, "close twice from closed is quiet");

    memset(ip4, 0, sizeof ip4);
    check(spxn_resolve(COLLECTOR, ip4) == SPXN_OK, "resolve dotted address");
    check(ip4[0] == SPXN_COLLECTOR_A && ip4[1] == SPXN_COLLECTOR_B &&
              ip4[2] == SPXN_COLLECTOR_C && ip4[3] == SPXN_COLLECTOR_D,
          "resolve gives big-endian ipv4");

    check(spxn_connect(ip4, 443) == SPXN_EPORT, "connect 443 refused");
    check(spxn_connect(ip4, 22) == SPXN_EPORT, "connect 22 refused");
}

static void phase_a(void)
{
    char tail[32];

    if (spxn_connect(ip4, COLLECTOR_PORT) != SPXN_OK) {
        say("FAIL connect to collector");
        failures++;
        return;
    }
    check(1, "connect to collector");

    /* Tell the collector where to knock for phase B. */
    sprintf(tail, "LISTEN %u", (unsigned)SPXN_LISTEN_PORT);
    say(tail);

    if (spxn_send_all(report, report_len, 2000u) != SPXN_OK) {
        failures++;
    }
    spxn_close();
    report_len = 0;
}

static void phase_refusal(void)
{
    int16_t r = spxn_connect(ip4, DEAD_PORT);

    check(r == SPXN_EROM, "connect to a dead port fails");
    /* If the driver had leaked the socket or left the state dirty, this
       next connect would be refused as EBADSTATE. */
    check(spxn_poll() == SPXN_EBADSTATE, "failed connect leaves it closed");
}

static uint8_t save_register_dump(const uint8_t *pre, const uint8_t *live)
{
    static const char name[] = "spxn-regdump.bin";
    int16_t fd;
    int16_t n1;
    int16_t n2;

    if (spxf_select_slot(0) != SPXN_OK) return 0;
    (void)spxf_unlink(name);
    fd = spxf_open_raw(name, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC);
    if (fd < 0) return 0;
    n1 = spxf_write((uint8_t)fd, pre, 21);
    n2 = spxf_write((uint8_t)fd, live, 21);
    if (spxf_close((uint8_t)fd) != SPXN_OK) return 0;
    return (uint8_t)(n1 == 21 && n2 == 21);
}

static void phase_b(void)
{
    uint8_t pre[21];
    uint8_t live[21];
    int16_t listen_result;
    int16_t flags;
    uint8_t saved;

    /* Capture first, print later. Screen output is slow enough for the host's
       peer hold to expire, which would turn LIVE into CLOSE_WAIT. */
    listen_result = spxn_listen(SPXN_LISTEN_PORT);
    if (listen_result != SPXN_OK) {
        check(0, "listen for register probe");
        return;
    }
    spxn_rom_dump(pre);

    flags = wait_for(SPXN_POLLCON, 8);
    spxn_rom_dump(live);

    /* Persist the only two snapshots needed for the verdict before CLOSE.
       The same firmware path can leave ROM CLOSE waiting for DISCON forever
       on an inbound socket, so this diagnostic deliberately never enters it. */
    saved = save_register_dump(pre, live);

    check(1, "listen for register probe");
    report_socket_state("PRE", pre);
    check(flags > 0 && (flags & SPXN_POLLCON),
          "incoming handshake reports POLLCON");
    report_socket_state("LIVE", live);
    check(saved, "register dump saved to TNFS");
    say(saved ? "DONE register dump saved" : "DONE register dump failed");

    /* The host collector reads the file and terminates. Keep this diagnostic
       image away from inbound CLOSE/ACCEPT; those have separate proofs. */
    for (;;) {
    }
}

int main(void)
{
    printf("spxn proof\n");

    local_checks();
    phase_a();
    phase_refusal();
    phase_b();
    return 0;                       /* phase_b deliberately does not return */
}
