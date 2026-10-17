/* Private coordination between selectively linked driver modules. */

#ifndef SPXN_INTERNAL_H
#define SPXN_INTERNAL_H

#include <stdint.h>

#include "spxn.h"

/* TLS must resolve a hostname before CONNECT so the controller can recover
   SNI from its DNS cache. Keep the state check before that ROM call. */
int16_t spxn_internal_require_closed(void);
int16_t spxn_internal_connect_tls_ip(const uint8_t *ip4be) SPXN_FASTCALL;

/* A matchmaking host registers a stream socket in the lobby without ROM
   CONNECT. From CLOSED, open it and keep it as the connected stream for
   spxn_poll/send/recv/close. Returns the fd (0..255) or SPXN_*. */
int16_t spxn_internal_open_stream(void);

#endif
