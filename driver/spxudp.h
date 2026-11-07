/* Foreground UDP datagrams over the Spectranext ROM jump table.
 *
 * State is caller-owned so a temporary service such as SNTP adds no bytes to
 * the resident TCP backend. Buffers and endpoint records must be in Spectrum
 * RAM ($4000+). Calls are not reentrant and never belong in an ISR or NMI.
 */

#ifndef SPXUDP_H
#define SPXUDP_H

#include <stdint.h>

#include "spxn.h"

#define SPXUDP_EINVAL SPXN_EINVAL

/* Exact eight-byte ROM sockaddr layout. IPv4 is network order; the two
   uint16_t ports are host-order values in RAM. local_port=0 asks the ROM to
   choose an ephemeral port for SENDTO. RECVFROM writes the source endpoint. */
struct spxudp_endpoint {
    uint8_t ip4be[4];
    uint16_t port;
    uint16_t local_port;
};

struct spxudp_socket {
    uint8_t fd;
    uint8_t open;
    uint8_t poll_in;
};

/* Socket/endpoint pointers are required to be non-NULL. A payload buffer may
   be NULL only for a zero-byte datagram. open() initializes the caller-owned
   record; close it before opening it again. */
int16_t spxudp_open(struct spxudp_socket *socket) SPXN_FASTCALL;

/* One datagram per call. The ROM limit is 2047 bytes; lengths of 2048 or
   more are rejected here because ROM SENDTO would truncate them. Success
   returns the number of payload bytes accepted by the ROM. The firmware reads
   the destination when its worker sends, not when SENDTO returns: use one
   destination per socket, or wait a frame before changing it. */
int16_t spxudp_sendto(struct spxudp_socket *socket, const void *buffer,
                      uint16_t length,
                      const struct spxudp_endpoint *destination) SPXN_CALLEE;

/* Returns 0 when idle or SPXN_POLL* bits. Every call replaces any prior
   receive grant; one POLLIN permits one recvfrom. */
int16_t spxudp_poll(struct spxudp_socket *socket) SPXN_FASTCALL;

/* maximum == 0 returns 0 without the ROM and keeps the grant. Pass the full
   buffer capacity: ROM RECVFROM reads min(maximum, bytes queued) and does
   not stop at a datagram boundary, so a short maximum leaves a tail that the
   next call misreads as a datagram header. */
int16_t spxudp_recvfrom(struct spxudp_socket *socket, void *buffer,
                        uint16_t maximum,
                        struct spxudp_endpoint *source) SPXN_CALLEE;

/* Valid after init in every state. A failed ROM CLOSE still forgets the fd. */
void spxudp_close(struct spxudp_socket *socket) SPXN_FASTCALL;

#endif
