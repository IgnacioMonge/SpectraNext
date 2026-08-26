/* One-shot Windows ROM ACCEPT discriminator.
 *
 * Production spxn_listen() creates the listener. Proof-only code exposes its
 * exact fd, identifies the unique hardware bank at PRE SR=$14, persists that
 * identity, and then enters the isolated assembly probe. This completed
 * artifact compiles spxn_accept() as ENOTSUP so it retains one ACCEPT call.
 */

#include <stdint.h>
#include <string.h>

#include "proof_net.h"
#include "proof/rom_diag.h"
#include "spxn.h"
#include "spxn_rom.h"
#include "spxf.h"
#include "accept_proof/accept_logic.h"
#include "accept_proof/accept_probe.h"

#define SPXN_STRING_INNER(value) #value
#define SPXN_STRING(value) SPXN_STRING_INNER(value)
#define COLLECTOR                                 \
    SPXN_STRING(SPXN_COLLECTOR_A) "."             \
    SPXN_STRING(SPXN_COLLECTOR_B) "."             \
    SPXN_STRING(SPXN_COLLECTOR_C) "."             \
    SPXN_STRING(SPXN_COLLECTOR_D)
#define COLLECTOR_PORT 2000
#define LISTEN_PORT 2000

static uint8_t ip4[4];
static uint8_t trace[SPXN_ACCEPT_TRACE_SIZE] = {
    'A', 'C', 'P', 'T', 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
};

static void set_stage(uint8_t stage)
{
    trace[SPXN_ACCEPT_TRACE_STAGE] = stage;
    trace[SPXN_ACCEPT_TRACE_STAGE_COPY] = stage;
}

static uint8_t send_all(const uint8_t *buf, uint16_t len)
{
    uint16_t sent = 0;

    while (sent < len) {
        int16_t n = spxn_send(buf + sent, (uint16_t)(len - sent));
        if (n <= 0) return 0;
        sent = (uint16_t)(sent + n);
    }
    return 1;
}

static uint8_t announce(void)
{
    static const uint8_t line[] = "ACCEPT 2000\n";

    if (spxn_resolve(COLLECTOR, ip4) != SPXN_OK) return 0;
    if (spxn_connect(ip4, COLLECTOR_PORT) != SPXN_OK) return 0;
    if (!send_all(line, (uint16_t)(sizeof line - 1))) {
        spxn_close();
        return 0;
    }
    spxn_close();
    return 1;
}

static uint8_t save_trace(void)
{
    static const char name[] = "spxn-accept.bin";
    int16_t fd;
    int16_t written;

    if (spxf_select_slot(0) != SPXN_OK) return 0;
    (void)spxf_unlink(name);
    fd = spxf_open_raw(name, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC);
    if (fd < 0) return 0;
    written = spxf_write((uint8_t)fd, trace, sizeof trace);
    if (spxf_close((uint8_t)fd) != SPXN_OK) return 0;
    return (uint8_t)(written == sizeof trace);
}

static void stop_invalid(uint8_t reason, uint8_t persist)
{
    trace[SPXN_ACCEPT_TRACE_INVALID] = reason;
    set_stage(reason);
    if (persist) (void)save_trace();
    spxn_probe_border(2);      /* red: prerequisite or persistence failed */
    for (;;) {
    }
}

int main(void)
{
    uint8_t pre[SPXN_ACCEPT_DUMP_SIZE];
    uint8_t listen_fd;
    uint8_t bank_page;
    uint8_t bank;

    spxn_probe_border(1);      /* blue: setup or waiting for the peer */
    if (spxn_detect() != 1) stop_invalid(SPXN_ACCEPT_INVALID_DETECT, 0);
    set_stage(SPXN_ACCEPT_STAGE_DETECTED);

    if (!announce()) stop_invalid(SPXN_ACCEPT_INVALID_ANNOUNCE, 1);
    set_stage(SPXN_ACCEPT_STAGE_ANNOUNCED);

    if (spxn_listen(LISTEN_PORT) != SPXN_OK) {
        stop_invalid(SPXN_ACCEPT_INVALID_LISTEN, 1);
    }
    set_stage(SPXN_ACCEPT_STAGE_LISTENING);
    listen_fd = spxn_proof_listen_fd();
    trace[SPXN_ACCEPT_TRACE_LISTEN_FD] = listen_fd;

    spxn_rom_dump(pre);
    if (spxn_accept_find_listener(pre, &bank_page) != 1u) {
        stop_invalid(SPXN_ACCEPT_INVALID_BANK_COUNT, 1);
    }
    bank = (uint8_t)(bank_page - 0x14u);
    trace[SPXN_ACCEPT_TRACE_BANK_PAGE] = bank_page;
    trace[SPXN_ACCEPT_TRACE_MAP_VALUE] =
        listen_fd < 5u ? pre[(uint8_t)(16u + listen_fd)] : 0xFF;
    trace[SPXN_ACCEPT_TRACE_PRE_IR] = pre[(uint8_t)(bank * 4u + 2u)];
    trace[SPXN_ACCEPT_TRACE_PRE_SR] = pre[(uint8_t)(bank * 4u + 3u)];
    set_stage(SPXN_ACCEPT_STAGE_WAITING);

    /* Durable identity for the hang case. The collector has a fixed 10-second
       delay before connect-back, so this completes before the live peer. */
    if (!save_trace()) stop_invalid(SPXN_ACCEPT_INVALID_PRE_SAVE, 0);

    (void)spxn_accept_probe(trace);
    if (trace[SPXN_ACCEPT_TRACE_STAGE] != SPXN_ACCEPT_STAGE_RETURNED) {
        stop_invalid(trace[SPXN_ACCEPT_TRACE_INVALID], 1);
    }

    /* Assembly already painted green. Red after green means ACCEPT returned
       but its carry/A result could not be persisted, so the run is invalid. */
    if (!save_trace()) stop_invalid(SPXN_ACCEPT_INVALID_POST_SAVE, 0);
    for (;;) {
    }
}
