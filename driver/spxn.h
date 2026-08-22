/* Spectranext comms backend — public API.
 *
 * Contract, state machine and rules: docs/driver.md.
 * ROM jump table: docs/sockets.md. Files are a separate surface
 * (docs/storage.md) and are not part of this driver.
 *
 * Every public call returns with the cart paged out. Foreground only:
 * not from an ISR, not from NMI, not reentrant. Buffers must live in
 * Spectrum RAM ($4000+), never in the cart window $0000-$3FFF.
 */

#ifndef SPXN_H
#define SPXN_H

#include <stdint.h>

#ifdef SPXN_HOST
#define SPXN_CALLEE
#define SPXN_FASTCALL
#else
#define SPXN_CALLEE   __z88dk_callee
#define SPXN_FASTCALL __z88dk_fastcall
#endif

#define SPXN_OK          0
#define SPXN_EROM       -1  /* jump table returned carry */
#define SPXN_EBADSTATE  -2  /* wrong state for this call */
#define SPXN_EPORT      -3  /* forbidden destination port */
#define SPXN_ENOTSUP    -4  /* not a Spectranext, or not in v0 */
#define SPXN_EPOLLIN    -5  /* recv without POLLIN */
#define SPXN_ECOUNT     -6  /* byte count cannot fit a non-negative result */

/* poll() flag bits, as the ROM reports them */
#define SPXN_POLLCON     1  /* peer reached a listening socket */
#define SPXN_POLLHUP     2  /* peer closed */
#define SPXN_POLLIN      4  /* data ready: recv will not block */
#define SPXN_POLLNVAL  128  /* poll error */

/* 1 = Spectranext, 0 = classic Spectranet, -1 = no cartridge.
   Not the SPXN_* table. Only 1 is supported in v0. */
int16_t spxn_detect(void);

/* Writes four big-endian IPv4 bytes, ready for spxn_connect(). */
int16_t spxn_resolve(const char *name, uint8_t *ip4be) SPXN_CALLEE;

/* Raw TCP. Rejects destination 22 and 443 with SPXN_EPORT: those are
   the cart's SSH and TLS offloads, not byte streams. */
int16_t spxn_connect(const uint8_t *ip4be, uint16_t port) SPXN_CALLEE;

int16_t spxn_listen(uint16_t port) SPXN_FASTCALL;

/* Inbound TCP is not usable on the tested Spectranext firmware: the ROM
   ACCEPT hard-locks after a real peer handshake. Refuse without ROM I/O. */
int16_t spxn_accept(void);

/* Listening or connected sockets: 0 when idle, else flag bits, else SPXN_*.
   POLLCON is observable for diagnostics but does not make ACCEPT usable. */
int16_t spxn_poll(void);

/* Returns bytes sent, 0..len. A short send is success, not an error:
   the caller sends the remainder. */
int16_t spxn_send(const void *buf, uint16_t len) SPXN_CALLEE;

/* Returns bytes received. Only after poll() reported SPXN_POLLIN, else
   SPXN_EPOLLIN: the ROM's RECV blocks. One poll permits one recv. */
int16_t spxn_recv(void *buf, uint16_t max) SPXN_CALLEE;

/* Valid from every state, including CLOSED. */
void spxn_close(void);

/* Diagnostics, not part of the contract: the error byte the ROM left in
   A on the last carry (include/errno.inc, e.g. ECONNREFUSED $FA). */
uint8_t spxn_rom_error(void);

#endif
