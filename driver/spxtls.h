/* Optional Spectranext TLS 1.2 client offload. */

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

#endif
