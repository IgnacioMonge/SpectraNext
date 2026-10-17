/* Spectranext comms backend — state machine and rules.
 *
 * Ordinary C on purpose: everything the ROM does not do itself lives
 * here, so it can be run and tested on a PC (tests/). The ROM contact
 * surface is spxn_rom.asm.
 *
 * docs/driver.md is the contract this file implements.
 */

#include "spxn.h"
#include "spxn_internal.h"
#include "spxn_rom.h"

#define ST_CLOSED     0
#define ST_LISTENING  1
#define ST_CONNECTED  2
#define ST_SINGLE     3

static uint8_t state = ST_CLOSED;
static uint8_t listen_fd;
static uint8_t conn_fd;
static uint8_t have_listen;

/* The latest successful POLLIN poll permits one recv. Cleared by every
   later poll and when used, so stale readiness cannot authorize RECV. */
static uint8_t poll_in;

#if defined(SPXN_ACCEPT_PROOF) || defined(SPXN_ACCEPT_DATA_PROOF)
/* Internal diagnostic seam. It is absent from normal builds and deliberately
   not declared in spxn.h: products must not depend on driver state. */
uint8_t spxn_proof_listen_fd(void)
{
    return listen_fd;
}
#endif

#ifdef SPXN_ACCEPT_DATA_PROOF
uint8_t spxn_proof_conn_fd(void)
{
    return conn_fd;
}
#endif

/* Returns non-zero if the ROM set carry. The shared trampoline remembers A. */
static uint8_t rom_failed(uint8_t flags)
{
    return (uint8_t)(flags & ROM_CARRY);
}

static void rom_close(uint8_t fd)
{
    spxn_regs.a = fd;
    /* A failed CLOSE still forgets the handle: it is unusable either
       way, and reusing it would be worse than leaking it. */
    (void)spxn_rom_hlcall(ROM_CLOSE);
}

/* SOCKET(SOCK_STREAM). Returns 0 on success and leaves the fd in *fd. */
static int16_t rom_socket(uint8_t *fd)
{
    spxn_regs.bc = SOCK_STREAM;          /* C = type */
    spxn_regs.de = 0u;                   /* D = $FF would make E a backend selector */
    if (rom_failed(spxn_rom_hlcall(ROM_SOCKET))) return SPXN_EROM;
    *fd = spxn_regs.a;
    return SPXN_OK;
}

static int16_t connect_stream(const uint8_t *ip4be, uint16_t port)
{
    uint8_t fd;
    int16_t err = rom_socket(&fd);

    if (err != SPXN_OK) return err;

    spxn_regs.a = fd;
    spxn_regs.de = (uint16_t)(uintptr_t)ip4be;
    spxn_regs.bc = port;
    if (rom_failed(spxn_rom_hlcall(ROM_CONNECT))) {
        rom_close(fd);
        return SPXN_EROM;
    }

    conn_fd = fd;
    state = ST_CONNECTED;
    return SPXN_OK;
}

int16_t spxn_detect(void)
{
    return spxn_rom_detect();
}

int16_t spxn_status(struct spxn_status *out) SPXN_FASTCALL
{
    if (spxn_detect() != 1) return SPXN_ENOTSUP;

    spxn_regs.a = 0;                    /* controller status */
    spxn_regs.de = (uint16_t)(uintptr_t)out->ip4host;
    if (rom_failed(spxn_rom_ixcall(ROM_SPECTRANEXT))) return SPXN_EROM;

    out->controller = (uint8_t)(spxn_regs.bc >> 8); /* B */
    out->wifi = (uint8_t)spxn_regs.bc;              /* C */
    return SPXN_OK;
}

int16_t spxn_connect(const uint8_t *ip4be, uint16_t port) SPXN_CALLEE
{
    if (state != ST_CLOSED) return SPXN_EBADSTATE;
    if (spxn_detect() != 1) return SPXN_ENOTSUP;
    /* Destination 22 is the cart's SSH offload and 443 its TLS client;
       neither is the raw byte stream this call promises. */
    if (port == 22u || port == 443u) return SPXN_EPORT;

    return connect_stream(ip4be, port);
}

int16_t spxn_internal_require_closed(void)
{
    return state == ST_CLOSED ? SPXN_OK : SPXN_EBADSTATE;
}

int16_t spxn_internal_connect_tls_ip(const uint8_t *ip4be) SPXN_FASTCALL
{
    if (state != ST_CLOSED) return SPXN_EBADSTATE;

    /* spxtls_connect() has just completed the Spectranext-only resolver
       call. Port 443 is the controller's explicit TLS client offload. */
    return connect_stream(ip4be, 443u);
}

int16_t spxn_internal_open_stream(void)
{
    uint8_t fd;
    int16_t err;

    if (state != ST_CLOSED) return SPXN_EBADSTATE;

    /* spxmatch_open() has just resolved the service; the controller pairs
       this socket, so it never sees ROM CONNECT. */
    err = rom_socket(&fd);
    if (err != SPXN_OK) return err;

    conn_fd = fd;
    poll_in = 0;
    state = ST_CONNECTED;
    return fd;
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

#ifdef SPXN_ACCEPT_PROOF
    /* Keep the completed low-level discriminator isolated: its assembly owns
       the sole ACCEPT call and its static gate depends on that property. */
    return SPXN_ENOTSUP;
#else
    spxn_regs.a = listen_fd;
    if (rom_failed(spxn_rom_hlcall(ROM_ACCEPT))) return SPXN_EROM;

    conn_fd = spxn_regs.a;
    state = ST_CONNECTED;
    return SPXN_OK;
#endif
}

/* One-client service: the listening bank is already the TCP stream after
   POLLCON. Transfer its ownership without ROM ACCEPT opening a second listener.
   The ordinary spxn_accept() policy remains available and unchanged. */
int16_t spxn_accept_single(void)
{
    int16_t flags;

    if (state != ST_LISTENING) return SPXN_EBADSTATE;
    flags = spxn_poll();
    if (flags < 0) return flags;
    if ((flags & (SPXN_POLLCON | SPXN_POLLNVAL)) != SPXN_POLLCON)
        return SPXN_EBADSTATE;

    conn_fd = listen_fd;
    have_listen = 0;
    state = ST_SINGLE;
    return SPXN_OK;
}

int16_t spxn_poll(void)
{
    uint8_t fd;
    uint8_t flags;
    uint8_t bits;

    if (state == ST_LISTENING) fd = listen_fd;
    else if (state >= ST_CONNECTED) fd = conn_fd;
    else return SPXN_EBADSTATE;

    poll_in = 0;
    spxn_regs.a = fd;
    flags = spxn_rom_hlcall(ROM_POLLFD);
    if (rom_failed(flags)) return SPXN_EROM;
    if (flags & ROM_ZERO) return 0;      /* nothing ready */

    bits = (uint8_t)(spxn_regs.bc & 0xFFu);
    /* ROM ACCEPT normally clears CON. A consumed listener has no ACCEPT,
       so suppress its persistent notification after the ownership transfer. */
    if (state == ST_SINGLE) bits &= (uint8_t)~SPXN_POLLCON;
    if (state >= ST_CONNECTED && (bits & SPXN_POLLIN)) poll_in = 1;
    return (int16_t)bits;
}

int16_t spxn_send(const void *buf, uint16_t len) SPXN_CALLEE
{
    if (state < ST_CONNECTED) return SPXN_EBADSTATE;

    spxn_regs.a = conn_fd;
    spxn_regs.de = (uint16_t)(uintptr_t)buf;
    spxn_regs.bc = len;
    if (rom_failed(spxn_rom_hlcall(ROM_SEND))) return SPXN_EROM;
    if (spxn_regs.bc > len) return SPXN_EPROTO;

    /* Short send is success. The caller sends the rest. */
    return (int16_t)spxn_regs.bc;
}

int16_t spxn_recv(void *buf, uint16_t max) SPXN_CALLEE
{
    if (state < ST_CONNECTED) return SPXN_EBADSTATE;
    /* RECV blocks until data arrives, so it is only safe once poll has
       said there is some. */
    if (!poll_in) return SPXN_EPOLLIN;
    poll_in = 0;

    spxn_regs.a = conn_fd;
    spxn_regs.de = (uint16_t)(uintptr_t)buf;
    spxn_regs.bc = max;
    if (rom_failed(spxn_rom_hlcall(ROM_RECV))) return SPXN_EROM;
    if (spxn_regs.bc > max) return SPXN_EPROTO;

    return (int16_t)spxn_regs.bc;
}

void spxn_close(void)
{
    if (state >= ST_CONNECTED) rom_close(conn_fd);
    if (have_listen) {
        rom_close(listen_fd);
        have_listen = 0;
    }
    poll_in = 0;
    state = ST_CLOSED;
}
