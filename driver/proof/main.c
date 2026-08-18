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

#include "spxn.h"
#include "spxn_rom.h"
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
#define LISTEN_PORT 2000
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

static uint8_t save_register_dump(const uint8_t *pre, const uint8_t *live)
{
    static const char name[] = "spxn-regdump.bin";
    int16_t fd;
    int16_t n1;
    int16_t n2;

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
    int16_t accept_result;
    int16_t flags;
    uint8_t saved;

    /* Capture first, print later. Screen output is slow enough for the host's
       peer hold to expire, which would turn LIVE into CLOSE_WAIT. */
    listen_result = spxn_listen(LISTEN_PORT);
    if (listen_result != SPXN_OK) {
        check(0, "listen for register probe");
        return;
    }
    spxn_rom_dump(pre);

    flags = wait_for(SPXN_POLLCON, 8);
    spxn_rom_dump(live);

    /* This must return immediately and must not enter the ROM's hard lock. */
    accept_result = spxn_accept();

    /* Persist the only two snapshots needed for the verdict before CLOSE.
       The same firmware path can leave ROM CLOSE waiting for DISCON forever
       on an inbound socket, so this diagnostic deliberately never enters it. */
    saved = save_register_dump(pre, live);

    check(1, "listen for register probe");
    report_socket_state("PRE", pre);
    check((flags & SPXN_POLLCON) != 0, "incoming handshake reports POLLCON");
    report_socket_state("LIVE", live);
    check(accept_result == SPXN_ENOTSUP, "unsafe accept refused");
    check(saved, "register dump saved to TNFS");
    say(saved ? "DONE register dump saved" : "DONE register dump failed");

    /* The host collector reads the file and terminates. Keep this diagnostic
       image away from every known-blocking inbound CLOSE/ACCEPT path. */
    for (;;) {
    }
}

static void phase_relisten(void)
{
    check(spxn_listen(LISTEN_PORT) == SPXN_OK, "listen again after close");
    spxn_close();
    check(spxn_listen(LISTEN_PORT) == SPXN_OK, "and once more");
    spxn_close();
}

/* Files are a separate surface, and two of its questions are still open:
   whether O_CREAT survives an 8-bit D, and whether the cart stamps a real
   time into STAT (docs/porting.md, questions 2 and 8). The file lands on
   whatever slot is current, which after boot.zx is the PC's folder — so
   the answer is visible from both ends. */
static void phase_files(void)
{
    static const char name[] = "spxn-proof.txt";
    static const char body[] = "written by the spectrum\n";
    struct spxf_stat st;
    char line[64];
    int16_t fd;
    int16_t n;

    /* Make repeated proof runs deterministic. A missing path is harmless. */
    (void)spxf_unlink(name);

    /* Encoding A: flags in D, mode in E, as vfsinterface.txt says. */
    fd = spxf_open_raw(name, (uint16_t)((SPXF_WRONLY << 8) | 0xB6));
    if (fd < 0) {
        say("INFO open A (D=flags,E=mode) refused");
        /* Encoding B: the whole 16-bit flag word in DE, which is the
           only way O_CREAT could reach the ROM at all. */
        fd = spxf_open_raw(name, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC);
        if (fd < 0) {
            check(0, "open a file for writing");
            return;
        }
        say("INFO open B (DE=16-bit flags) worked");
    } else {
        say("INFO open A (D=flags,E=mode) worked");
    }

    n = spxf_write((uint8_t)fd, body, (uint16_t)(sizeof body - 1));
    check(n == (int16_t)(sizeof body - 1), "write a file");
    check(spxf_close((uint8_t)fd) == SPXN_OK, "close a file");
    check(spxf_open_count() == 0, "no file handle left open");

    if (spxf_stat(name, &st) == SPXN_OK) {
        sprintf(line, "INFO stat size %u mtime %04X%04X",
                (unsigned)st.size,
                (unsigned)(st.mtime >> 16), (unsigned)(st.mtime & 0xFFFFu));
        say(line);
        check(st.size == (uint32_t)(sizeof body - 1), "stat reports the size");
        check(st.mtime != 0, "stat reports a time at all");
    } else {
        check(0, "stat the file");
    }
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
    return 0;                       /* phase_b deliberately does not return */
}
