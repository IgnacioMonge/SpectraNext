/* Optional stream helper layered over spxn_send().
 *
 * Products link spxn_stream.c when they want the driver to finish short TCP
 * sends. They provide spxn_send_idle(), normally one frame of cooperative
 * foreground work. A zero-byte SEND is backpressure, not disconnect.
 */

#ifndef SPXN_STREAM_H
#define SPXN_STREAM_H

#include "spxn.h"

#define SPXN_ESENDSTALL -6

void spxn_send_idle(void);

/* Sends the complete buffer. Returns SPXN_OK, the negative spxn_send() error,
   or SPXN_ESENDSTALL after zero_budget zero-byte sends. Positive short sends
   advance immediately; only zero-byte sends consume the budget and idle. */
int16_t spxn_send_all(const void *buf,
                      uint16_t len,
                      uint16_t zero_budget) SPXN_CALLEE;

#endif
