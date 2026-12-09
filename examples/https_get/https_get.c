/* Fetch a web page over HTTPS and print its status line and size.
   The cartridge performs TLS; the Spectrum sends and receives plaintext.
   The same poll/recv loop serves plain TCP after spxn_connect(). */
#include <stdint.h>
#include <stdio.h>
#include "spxn.h"
#include "spxn_stream.h"
#include "spxtls.h"

/* The z88dk startup disables interrupts; HALT needs them to wait a frame. */
#pragma output CRT_ENABLE_EIDI = 0x03

#define HOST "example.org"
#define IDLE_LIMIT 500u  /* frames without data, about 10 seconds */

static const char request[] =
    "GET / HTTP/1.0\r\nHost: " HOST "\r\nConnection: close\r\n\r\n";
static uint8_t buffer[512];

static void wait_frame(void)
{
    __asm
        halt
    __endasm;
}

/* spxn_send_all() calls this while the cartridge accepts no bytes. */
void spxn_send_idle(void)
{
    wait_frame();
}

static int fail(const char *step, int16_t error)
{
    printf("%s failed: %d (ROM $%02X)\n", step, error, spxn_rom_error());
    spxn_close();
    return 1;
}

int main(void)
{
    uint32_t total = 0;
    uint16_t idle = 0;
    uint8_t status_line = 1;
    int16_t result;
    int16_t received;
    int16_t i;

    if (spxn_detect() != 1) {
        puts("Spectranext cartridge required");
        return 1;
    }
    puts("Connecting to " HOST);
    result = spxtls_connect(HOST);
    if (result < 0) return fail("Connect", result);
    result = spxn_send_all(request, sizeof request - 1u, 250u);
    if (result < 0) return fail("Send", result);

    for (;;) {
        result = spxn_poll();
        if (result < 0) return fail("Poll", result);
        if (result & SPXN_POLLNVAL) return fail("Poll", SPXN_EPROTO);
        if (result & SPXN_POLLIN) {
            /* One POLLIN permits exactly one recv. Drain the data before
               acting on a hangup reported with it. */
            received = spxn_recv(buffer, sizeof buffer);
            if (received < 0) return fail("Receive", received);
            if (received > 0) {
                for (i = 0; status_line && i < received; ++i) {
                    if (buffer[i] == '\r' || buffer[i] == '\n') {
                        status_line = 0;
                        putchar('\n');
                    } else {
                        putchar(buffer[i]);
                    }
                }
                total += (uint16_t)received;
                idle = 0;
                continue;
            }
        }
        if (result & SPXN_POLLHUP) break;
        if (++idle == IDLE_LIMIT) {
            puts("Timed out");
            spxn_close();
            return 1;
        }
        wait_frame();
    }
    spxn_close();
    if (total == 0u) {
        puts("No response: TLS handshake or certificate check failed");
        return 1;
    }
    printf("Received %lu bytes\n", (unsigned long)total);
    return 0;
}
