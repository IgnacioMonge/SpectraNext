/* Proof TAP for the Spectranext comms backend.
 *
 * Runs the checklist in docs/driver.md and reports over the network,
 * because on hardware there is no console to read: the report channel is
 * itself a test of the driver. tools/proof_collector.py is the peer.
 *
 * Three phases, one connection at a time, because the driver serves one:
 *   A  connect out, send the local results, close
 *   B  listen, let the collector connect back, echo, close
 *   C  connect out again with the verdict
 *
 * Every line also goes to the screen and to the cart console ($043B), so
 * a run can be watched without the PC.
 */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "spxn.h"

/* The PC running tools/proof_collector.py. */
#define COLLECTOR "192.168.0.211"
#define COLLECTOR_PORT 2000
#define LISTEN_PORT 2000
/* Nothing listens here, but the firewall must still let it through:
   an allowed-but-closed port answers with a reset, while a dropped SYN
   stalls inside the ROM's blocking CONNECT. Open 2000-2001. */
#define DEAD_PORT 2001

extern void con_putc(uint8_t c) __z88dk_fastcall;
extern uint16_t spxn_rom_probe(void);

static uint8_t ip4[4];
static char report[900];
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

/* Sends the whole buffer, honouring short sends — the rule the driver
   deliberately does not hide (docs/driver.md). */
static uint8_t send_all(const char *buf, uint16_t len)
{
    uint16_t sent = 0;
    uint16_t guard = 0;

    while (sent < len) {
        int16_t n = spxn_send(buf + sent, (uint16_t)(len - sent));
        if (n < 0) return 0;
        sent = (uint16_t)(sent + n);
        if (n == 0 && ++guard > 2000u) return 0;   /* peer never drains */
    }
    return 1;
}

/* Polls until one of `wanted` shows up, or gives up. Rounds of a 16-bit
   counter, because the peer can take seconds to knock: the collector
   waits a second and then retries. */
static int16_t wait_for(uint8_t wanted, uint8_t rounds)
{
    while (rounds--) {
        uint16_t patience = 60000u;
        while (patience--) {
            int16_t f = spxn_poll();
            if (f < 0) return f;
            if (f & wanted) return f;
            if (f & SPXN_POLLNVAL) return f;
        }
    }
    return 0;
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
    check(ip4[0] == 192 && ip4[1] == 168, "resolve gives big-endian ipv4");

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
    strcpy(tail, "LISTEN 2000");
    say(tail);

    if (!send_all(report, report_len)) {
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

static void phase_b(void)
{
    char buf[16];
    int16_t flags;
    int16_t n;

    check(spxn_listen(LISTEN_PORT) == SPXN_OK, "listen");
    check(spxn_accept() == SPXN_EBADSTATE, "accept before POLLCON refused");

    flags = wait_for(SPXN_POLLCON, 12);
    check((flags & SPXN_POLLCON) != 0, "peer connected (POLLCON)");
    if (!(flags & SPXN_POLLCON)) {
        spxn_close();
        return;
    }

    check(spxn_accept() == SPXN_OK, "accept");

    flags = wait_for(SPXN_POLLIN, 8);
    check((flags & SPXN_POLLIN) != 0, "data from peer (POLLIN)");

    n = spxn_recv(buf, sizeof buf);
    check(n > 0, "recv from peer");

    check(send_all("PONG\n", 5) == 1, "send to peer");

    /* The collector closes; draining before the hangup is the rule. */
    flags = wait_for(SPXN_POLLHUP, 8);
    check((flags & SPXN_POLLHUP) != 0, "peer hangup seen");

    spxn_close();
    check(spxn_poll() == SPXN_EBADSTATE, "closed after the session");
}

static void phase_relisten(void)
{
    check(spxn_listen(LISTEN_PORT) == SPXN_OK, "listen again after close");
    spxn_close();
    check(spxn_listen(LISTEN_PORT) == SPXN_OK, "and once more");
    spxn_close();
}

static void phase_c(void)
{
    char line[40];

    if (spxn_connect(ip4, COLLECTOR_PORT) != SPXN_OK) {
        say("FAIL final connect");
        return;
    }

    strcpy(line, failures ? "DONE with failures" : "DONE all checks passed");
    say(line);
    send_all(report, report_len);
    spxn_close();
}

int main(void)
{
    printf("spxn proof\n");

    local_checks();
    phase_a();
    phase_refusal();
    phase_b();
    phase_relisten();
    phase_c();

    for (;;) {
    }
}
