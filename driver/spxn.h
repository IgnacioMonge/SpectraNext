/* Spectranext comms backend — public API.
 *
 * Function reference: docs/api.md. State machine and rules: docs/driver.md.
 * ROM jump table: docs/sockets.md. Files use the separate spxf.h surface
 * (docs/storage.md).
 *
 * Every public call returns with the cart paged out. Foreground only:
 * not from an ISR, not from NMI, not reentrant. Buffers must live in
 * Spectrum RAM ($4000+), never in the cart window $0000-$3FFF.
 */

#ifndef SPXN_H
#define SPXN_H

#include <stdint.h>

/* Public source/API contract. Increment MAJOR for incompatible declarations,
   MINOR for backward-compatible surface additions, PATCH for fixes that
   restore the documented semantics without changing declarations. */
#define SPXN_API_VERSION_MAJOR 0u
#define SPXN_API_VERSION_MINOR 19u
#define SPXN_API_VERSION_PATCH 0u
/* Packed as 0xMMmmpp: major, minor, patch. */
#define SPXN_API_VERSION 0x001300UL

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
#define SPXN_ENOTSUP    -4  /* not a Spectranext, or unsupported here */
#define SPXN_EPOLLIN    -5  /* recv without POLLIN */
#define SPXN_EINVAL     -6  /* invalid pointer, size, or argument */
#define SPXN_EPROTO     -7  /* ROM returned a result outside its contract */
#define SPXN_ESENDSTALL -8  /* SEND made no progress within caller budget */

/* Public byte-count APIs return int16_t; len/max <= 32767 is a precondition. */
#define SPXN_MAX_IO_SIZE 32767u

/* poll() flag bits, as the ROM reports them */
#define SPXN_POLLCON     1  /* peer reached a listening socket */
#define SPXN_POLLHUP     2  /* peer closed */
#define SPXN_POLLIN      4  /* data ready: recv will not block */
#define SPXN_POLLNVAL  128  /* poll error */

/* 1 = Spectranext, 0 = classic Spectranet, -1 = no cartridge.
   Not the SPXN_* table. Only 1 is supported. */
int16_t spxn_detect(void);

struct spxn_status {
    uint8_t controller;
    uint8_t wifi;
    uint8_t ip4host[4];
};

/* spxn_status.controller. Op 0 answers from controller memory without an
   ESP round trip, so it is safe to poll. Require READY before Wi-Fi or
   engine calls. */
#define SPXN_CONTROLLER_NOT_READY 0u
#define SPXN_CONTROLLER_UPDATING  1u
#define SPXN_CONTROLLER_READY     2u

/* Longest name spxn_resolve() accepts: controller op 5 copies 64 bytes. */
#define SPXN_HOST_MAX 63u

/* Pointer arguments are caller preconditions: required objects and byte
   buffers are non-NULL; send/recv counts do not exceed SPXN_MAX_IO_SIZE. */

/* Read controller, Wi-Fi and IPv4 state through SPECTRANEXT op 0.
   The address is in host order, exactly as returned by the cartridge.
   SPXN_OMIT_STATUS leaves it out of spxn.c; link spxn_status.c instead. */
int16_t spxn_status(struct spxn_status *out) SPXN_FASTCALL;

/* Writes four big-endian IPv4 bytes, ready for spxn_connect(). Names longer
   than SPXN_HOST_MAX return SPXN_EINVAL without reaching the ROM. */
int16_t spxn_resolve(const char *name, uint8_t *ip4be) SPXN_CALLEE;

/* Raw TCP. Rejects destination 22 and 443 with SPXN_EPORT: those are
   the cart's SSH and TLS offloads, not byte streams. */
int16_t spxn_connect(const uint8_t *ip4be, uint16_t port) SPXN_CALLEE;

int16_t spxn_listen(uint16_t port) SPXN_FASTCALL;

/* Accept one peer and make the returned fd the connected stream. Hardware
   proof requires a distinct listener fd and accepted fd. ROM ACCEPT spins
   with interrupts off, no timeout and no exit on disconnect until a peer
   arrives: call it only after poll() reported SPXN_POLLCON, when it returns
   at once. SPXN_OMIT_ACCEPT
   leaves it out of spxn.c for consumers that only call spxn_accept_single(). */
int16_t spxn_accept(void);

/* One-client alternative: after a fresh POLLCON, consume the listener as the
   connected stream without opening a replacement listener. No ROM ACCEPT.
   No POLLCON or POLLNVAL returns EBADSTATE and retains the listener; ROM errors
   propagate. A new poll is still required before recv. close() closes one fd.
   Connected polls suppress persistent POLLCON so an idle stream returns zero. */
int16_t spxn_accept_single(void);

/* Listening or connected sockets: 0 when idle, else flag bits, else SPXN_*.
   POLLCON is observable on a listener but does not by itself create a
   connected state; connected polls suppress it.
   Every call replaces any prior POLLIN receive grant. */
int16_t spxn_poll(void);

/* Largest single ROM SEND; longer requests return a short send. */
#define SPXN_SEND_MAX 1024u

/* Returns bytes sent, 0..min(len, SPXN_SEND_MAX). A short send is success,
   not an error: the caller sends the remainder. */
int16_t spxn_send(const void *buf, uint16_t len) SPXN_CALLEE;

/* Returns bytes received. Only after the latest poll() reported SPXN_POLLIN,
   else SPXN_EPOLLIN: the ROM's RECV blocks. One POLLIN permits one recv.
   max == 0 returns 0 without the ROM and keeps the grant. */
int16_t spxn_recv(void *buf, uint16_t max) SPXN_CALLEE;

/* Valid from every state, including CLOSED. */
void spxn_close(void);

/* Diagnostics, not part of the contract: the error byte the ROM left in
   A on the last carry (include/errno.inc, e.g. ECONNREFUSED $FA). Snapshot
   it immediately: a later failing call through any shared ROM trampoline
   replaces it. */
uint8_t spxn_rom_error(void);

/* Documented spxn_rom_error() values (Spectranet include/errno.inc). These
   are ROM bytes, not SPXN_* results or host C errno numbers. File calls
   OPEN, READ, WRITE, STAT and MOUNT translate a real errno; UNLINK, MKDIR,
   RMDIR, RENAME, CHMOD, CHDIR and GETCWD do not (docs/storage.md). */
#define SPXN_ROM_ENOENT       0x02u  /* no such file or directory */
#define SPXN_ROM_EIO          0x03u  /* I/O error */
#define SPXN_ROM_EEXIST       0x0Bu  /* file exists */
#define SPXN_ROM_ENAMETOOLONG 0x15u  /* name too long */
#define SPXN_ROM_ECONNREFUSED 0xFAu  /* connection refused */

/* Clear the shared diagnostic byte before one ROM call whose own error must
   be attributed precisely. This does not alter the ROM or VFS state. */
void spxn_rom_error_clear(void);

#endif
