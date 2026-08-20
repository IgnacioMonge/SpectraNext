/* Live HTTPS proof for the Spectranext port-443 TLS offload. */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "spxn.h"
#include "spxn_stream.h"
#include "spxtls.h"

#define TLS_HOST "example.org"

static const char request[] =
    "GET / HTTP/1.0\r\n"
    "Host: " TLS_HOST "\r\n"
    "Connection: close\r\n\r\n";

static uint8_t response[256];

extern void con_putc(uint8_t c) __z88dk_fastcall;

static void say(const char *text)
{
    uint16_t i = 0u;

    printf("%s\n", text);
    while (text[i] != '\0') con_putc((uint8_t)text[i++]);
    con_putc('\n');
}

void spxn_send_idle(void)
{
}

static int16_t receive_prefix(void)
{
    uint16_t used = 0u;
    uint8_t rounds = 12u;

    while (rounds--) {
        uint16_t patience = 60000u;

        while (patience--) {
            int16_t flags = spxn_poll();

            if (flags < 0) return flags;
            if ((flags & SPXN_POLLNVAL) != 0) return SPXN_EPROTO;
            if ((flags & SPXN_POLLIN) != 0) {
                int16_t count = spxn_recv(response + used,
                                          (uint16_t)(sizeof response - used));
                if (count < 0) return count;
                used = (uint16_t)(used + (uint16_t)count);
                if (used >= 5u) return (int16_t)used;
            }
            if ((flags & SPXN_POLLHUP) != 0) return SPXN_EPROTO;
        }
    }
    return 0;
}

static int fail(const char *stage, int16_t result)
{
    char line[48];

    sprintf(line, "FAIL %s %d ROM %u", stage, result,
            (unsigned)spxn_rom_error());
    say(line);
    spxn_close();
    say("DONE");
    return 1;
}

int main(void)
{
    int16_t result;

    say("SPXTLS PROOF");
    if (spxn_detect() != 1) return fail("DETECT", SPXN_ENOTSUP);
    say("OK DETECT");

    result = spxtls_connect(TLS_HOST);
    if (result != SPXN_OK) return fail("TLS CONNECT", result);
    say("OK TLS CONNECT");

    result = spxn_send_all(request, (uint16_t)(sizeof request - 1u), 200u);
    if (result != SPXN_OK) return fail("HTTPS SEND", result);
    say("OK HTTPS SEND");

    result = receive_prefix();
    if (result < 5) return fail("HTTPS RECV", result);
    if (memcmp(response, "HTTP/", 5u) != 0) return fail("HTTP PREFIX",
                                                        SPXN_EPROTO);
    say("OK HTTP PREFIX");

    spxn_close();
    say("PASS");
    say("DONE");
    return 0;
}
