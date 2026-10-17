/* Private coordination between selectively linked driver modules. */

#ifndef SPXN_INTERNAL_H
#define SPXN_INTERNAL_H

#include <stdint.h>

#include "spxn.h"

/* TLS must resolve a hostname before CONNECT so the controller can recover
   SNI from its DNS cache. Keep the state check before that ROM call. */
int16_t spxn_internal_require_closed(void);
int16_t spxn_internal_connect_tls_ip(const uint8_t *ip4be) SPXN_FASTCALL;

/* A matchmaking host opens a stream socket itself and never issues ROM
   CONNECT. Call only in CLOSED (spxn_internal_require_closed() first): make
   fd the connected stream for spxn_poll/send/recv/close. */
void spxn_internal_adopt_stream(uint8_t fd) SPXN_FASTCALL;

/* Current connected stream descriptor, or SPXN_EBADSTATE. No ROM call. */
int16_t spxn_internal_stream_fd(void);

#endif
