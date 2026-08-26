/* One-shot accepted-fd data-path validation.
 *
 * It exercises the production ACCEPT implementation, persists its result to a
 * distinct filename, then proves POLL/RECV/SEND on the returned fd with Q -> R.
 */

#include <stdint.h>

#include "proof_net.h"
#include "spxn.h"
#include "spxf.h"
#include "accept_data_proof/accept_data_proof.h"

#define SPXN_STRING_INNER(value) #value
#define SPXN_STRING(value) SPXN_STRING_INNER(value)
#define COLLECTOR                                 \
    SPXN_STRING(SPXN_COLLECTOR_A) "."             \
    SPXN_STRING(SPXN_COLLECTOR_B) "."             \
    SPXN_STRING(SPXN_COLLECTOR_C) "."             \
    SPXN_STRING(SPXN_COLLECTOR_D)
#define COLLECTOR_PORT 2000
#define LISTEN_PORT 2000
#define TRACE_SIZE 16

#define STAGE_ACCEPTED 1
#define STAGE_POLLED   2
#define STAGE_RECEIVED 3
#define STAGE_SENT     4

#define FAIL_DETECT   0xE1
#define FAIL_ANNOUNCE 0xE2
#define FAIL_LISTEN   0xE3
#define FAIL_ACCEPT   0xE4
#define FAIL_POLL     0xE5
#define FAIL_RECV     0xE6
#define FAIL_PAYLOAD  0xE7
#define FAIL_SEND     0xE8
#define FAIL_SAVE     0xE9

extern void spxn_data_border(uint8_t colour) __z88dk_fastcall;

static uint8_t ip4[4];
static uint8_t trace[TRACE_SIZE] = {
    'A', 'C', 'P', 'D', 0, 0, 0xFF, 0, 0, 0, 0, 0, 0, 0, 0, 0
};

static void stage(uint8_t value)
{
    trace[4] = value;
    trace[15] = value;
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
    static const uint8_t line[] = "ACCEPT-DATA 2000\n";
    if (spxn_resolve(COLLECTOR, ip4) != SPXN_OK) return 0;
    if (spxn_connect(ip4, COLLECTOR_PORT) != SPXN_OK) return 0;
    if (!send_all(line, (uint16_t)(sizeof line - 1))) {
        spxn_close();
        return 0;
    }
    spxn_close();
    return 1;
}

static uint8_t save_as(const char *name)
{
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

static void stop(uint8_t reason)
{
    trace[14] = reason;
    stage(reason);
    (void)save_as("spxn-accept-data.bin");
    spxn_data_border(2);
    for (;;) {
    }
}

static int16_t wait_input(void)
{
    uint8_t rounds = 8;
    while (rounds--) {
        uint16_t patience = 60000u;
        while (patience--) {
            int16_t flags = spxn_poll();
            if (flags < 0) return flags;
            if (flags & SPXN_POLLIN) return flags;
        }
    }
    return 0;
}

int main(void)
{
    int16_t result;
    int16_t flags;
    int16_t count;
    uint8_t byte = 0;

    spxn_data_border(1);       /* blue: setup */
    if (spxn_detect() != 1) stop(FAIL_DETECT);
    if (!announce()) stop(FAIL_ANNOUNCE);
    if (spxn_listen(LISTEN_PORT) != SPXN_OK) stop(FAIL_LISTEN);
    trace[5] = spxn_proof_listen_fd();

    spxn_data_border(6);       /* yellow: entering production ACCEPT */
    result = spxn_accept();
    trace[7] = (uint8_t)result;
    trace[8] = spxn_rom_error();
    if (result != SPXN_OK) stop(FAIL_ACCEPT);
    trace[6] = spxn_proof_conn_fd();
    stage(STAGE_ACCEPTED);
    spxn_data_border(5);       /* cyan: ACCEPT returned */

    if (!save_as("spxn-accept-return.bin")) stop(FAIL_SAVE);
    trace[13] = 1;

    flags = wait_input();
    trace[9] = (uint8_t)flags;
    if (flags <= 0 || !(flags & SPXN_POLLIN)) stop(FAIL_POLL);
    stage(STAGE_POLLED);

    count = spxn_recv(&byte, 1);
    trace[10] = (uint8_t)count;
    trace[11] = byte;
    if (count != 1) stop(FAIL_RECV);
    stage(STAGE_RECEIVED);
    if (byte != 'Q') stop(FAIL_PAYLOAD);

    count = spxn_send("R", 1);
    trace[12] = (uint8_t)count;
    if (count != 1) stop(FAIL_SEND);
    stage(STAGE_SENT);
    if (!save_as("spxn-accept-data.bin")) stop(FAIL_SAVE);

    spxn_data_border(4);       /* green: accepted fd exchanged Q -> R */
    for (;;) {
    }
}
