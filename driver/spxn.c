/* Spectranext comms backend — state machine and rules.
 *
 * Ordinary C on purpose: everything the ROM does not do itself lives
 * here, so it can be run and tested on a PC (tests/). The ROM contact
 * surface is spxn_rom.asm.
 *
 * docs/driver.md is the contract this file implements.
 */

#include "spxn.h"
#include "spxn_rom.h"

#define ST_CLOSED     0
#define ST_LISTENING  1
#define ST_CONNECTED  2

static uint8_t state = ST_CLOSED;
static uint8_t listen_fd;
static uint8_t conn_fd;
static uint8_t have_listen;
static uint8_t have_conn;

/* One poll permits one recv. Cleared when used, so a caller cannot poll
   once and then read blindly for ever. */
static uint8_t poll_in;

/* Returns non-zero if the ROM set carry, and remembers its error byte. */
static uint8_t rom_failed(uint8_t flags)
{
    if (flags & ROM_CARRY) {
        spxn_rom_error_set(spxn_regs.a);
        return 1;
    }
    return 0;
}

static void rom_close(uint8_t fd)
{
    spxn_regs.a = fd;
    /* A failed CLOSE still forgets the handle: it is unusable either
       way, and reusing it would be worse than leaking it. */
    (void)rom_failed(spxn_rom_hlcall(ROM_CLOSE));
}

/* SOCKET(SOCK_STREAM). Returns 0 on success and leaves the fd in *fd. */
static int16_t rom_socket(uint8_t *fd)
{
    spxn_regs.bc = SOCK_STREAM;          /* C = type */
    if (rom_failed(spxn_rom_hlcall(ROM_SOCKET))) return SPXN_EROM;
    *fd = spxn_regs.a;
    return SPXN_OK;
}

int16_t spxn_detect(void)
{
    return spxn_rom_detect();
}

int16_t spxn_resolve(const char *name, uint8_t *ip4be) SPXN_CALLEE
{
    if (spxn_detect() != 1) return SPXN_ENOTSUP;

    spxn_regs.hl = (uint16_t)(uintptr_t)name;
    spxn_regs.de = (uint16_t)(uintptr_t)ip4be;
    if (rom_failed(spxn_rom_ixcall(ROM_GETHOSTBYNAME))) return SPXN_EROM;
    return SPXN_OK;
}

int16_t spxn_connect(const uint8_t *ip4be, uint16_t port) SPXN_CALLEE
{
    uint8_t fd;
    int16_t err;

    if (state != ST_CLOSED) return SPXN_EBADSTATE;
    /* Destination 22 is the cart's SSH offload and 443 its TLS client;
       neither is the raw byte stream this call promises. */
    if (port == 22u || port == 443u) return SPXN_EPORT;
    if (spxn_detect() != 1) return SPXN_ENOTSUP;

    err = rom_socket(&fd);
    if (err != SPXN_OK) return err;

    spxn_regs.a = fd;
    spxn_regs.de = (uint16_t)(uintptr_t)ip4be;
    spxn_regs.bc = port;
    if (rom_failed(spxn_rom_hlcall(ROM_CONNECT))) {
        rom_close(fd);
        return SPXN_EROM;
    }

    conn_fd = fd;
    have_conn = 1;
    state = ST_CONNECTED;
    return SPXN_OK;
}

int16_t spxn_listen(uint16_t port) SPXN_FASTCALL
{
    uint8_t fd;
    int16_t err;

    if (state != ST_CLOSED) return SPXN_EBADSTATE;
    if (spxn_detect() != 1) return SPXN_ENOTSUP;

    err = rom_socket(&fd);
    if (err != SPXN_OK) return err;

    spxn_regs.a = fd;
    spxn_regs.de = port;                 /* host order; the ROM htons */
    if (rom_failed(spxn_rom_hlcall(ROM_BIND))) {
        rom_close(fd);
        return SPXN_EROM;
    }

    spxn_regs.a = fd;
    if (rom_failed(spxn_rom_hlcall(ROM_LISTEN))) {
        rom_close(fd);
        return SPXN_EROM;
    }

    listen_fd = fd;
    have_listen = 1;
    state = ST_LISTENING;
    return SPXN_OK;
}

int16_t spxn_accept(void)
{
    if (state != ST_LISTENING) return SPXN_EBADSTATE;

    /* The ROM's ACCEPT spins until the emulated W5100 Sn_SR becomes
       ESTABLISHED. Real Spectranext runs on 2026-08-18 showed POLLCON and a
       completed host TCP handshake while ACCEPT never returned, both with
       and without a preceding POLLFD. Never enter that hard lock in a
       deliverable backend. The proof TAP diagnoses the emulated registers. */
    return SPXN_ENOTSUP;
}

int16_t spxn_poll(void)
{
    uint8_t fd;
    uint8_t flags;
    uint8_t bits;

    if (state == ST_LISTENING) fd = listen_fd;
    else if (state == ST_CONNECTED) fd = conn_fd;
    else return SPXN_EBADSTATE;

    spxn_regs.a = fd;
    flags = spxn_rom_hlcall(ROM_POLLFD);
    if (rom_failed(flags)) {
        /* A failed poll did not establish readiness either. */
        if (state == ST_CONNECTED) poll_in = 0;
        return SPXN_EROM;
    }
    if (flags & ROM_ZERO) {
        /* An idle poll invalidates an earlier readiness result: RECV may
           block if the peer consumed the data in the meantime. */
        poll_in = 0;
        return 0;
    }

    bits = (uint8_t)(spxn_regs.bc & 0xFFu);
    if (state == ST_CONNECTED) {
        /* HUP/POLLNVAL without POLLIN is not permission to enter RECV. */
        poll_in = (uint8_t)((bits & SPXN_POLLIN) != 0);
    }
    return (int16_t)bits;
}

int16_t spxn_send(const void *buf, uint16_t len) SPXN_CALLEE
{
    if (state != ST_CONNECTED) return SPXN_EBADSTATE;
    if (len > 32767u) return SPXN_ECOUNT;

    spxn_regs.a = conn_fd;
    spxn_regs.de = (uint16_t)(uintptr_t)buf;
    spxn_regs.bc = len;
    if (rom_failed(spxn_rom_hlcall(ROM_SEND))) return SPXN_EROM;

    /* Short send is success. The caller sends the rest. */
    return (int16_t)spxn_regs.bc;
}

int16_t spxn_recv(void *buf, uint16_t max) SPXN_CALLEE
{
    if (state != ST_CONNECTED) return SPXN_EBADSTATE;
    /* RECV blocks until data arrives, so it is only safe once poll has
       said there is some. */
    if (!poll_in) return SPXN_EPOLLIN;
    if (max > 32767u) return SPXN_ECOUNT;
    poll_in = 0;

    spxn_regs.a = conn_fd;
    spxn_regs.de = (uint16_t)(uintptr_t)buf;
    spxn_regs.bc = max;
    if (rom_failed(spxn_rom_hlcall(ROM_RECV))) return SPXN_EROM;

    return (int16_t)spxn_regs.bc;
}

void spxn_close(void)
{
    if (have_conn) {
        rom_close(conn_fd);
        have_conn = 0;
    }
    if (have_listen) {
        rom_close(listen_fd);
        have_listen = 0;
    }
    poll_in = 0;
    state = ST_CLOSED;
}
