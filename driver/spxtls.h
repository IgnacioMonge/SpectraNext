/* Optional Spectranext TLS 1.2 client offload, any destination port. */

#ifndef SPXTLS_H
#define SPXTLS_H

#include <stdint.h>

#include "spxn.h"

#define SPXTLS_PORT 443u

/* Resolve hostname immediately before connecting to destination port 443.
   This ordering supplies the controller's DNS cache with the hostname used
   for SNI and certificate validation. On success use spxn_poll/send/recv and
   spxn_close exactly as for a connected TCP stream. */
int16_t spxtls_connect(const char *hostname) SPXN_FASTCALL;

/* The same on any destination port (MQTT 8883, IRC 6697, HTTPS elsewhere):
   ports other than 443 open the socket with the TLS backend selector
   (DE = $FFF0), as the vendor's tls-custom-port self-test does. The handshake
   may still be running when this returns; a SPXN_POLLHUP before data means
   the handshake or certificate check failed. */
int16_t spxtls_connect_port(const char *hostname, uint16_t port) SPXN_CALLEE;

#endif
