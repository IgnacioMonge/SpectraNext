/* Optional stream helper layered over spxn_send().
 *
 * Products link spxn_stream.c when they want the driver to finish short TCP
 * sends. They provide spxn_send_idle(), normally one frame of cooperative
 * foreground work. A zero-byte SEND is retried, not a disconnect; on
 * firmware 1.4-5217bab9 it is not backpressure either (docs/driver.md).
 */

#ifndef SPXN_STREAM_H
#define SPXN_STREAM_H

#include "spxn.h"

void spxn_send_idle(void);

/* Sends the complete buffer. Returns SPXN_OK, the negative spxn_send() error,
   or SPXN_ESENDSTALL when a zero-byte send is observed with no budget left.
   A positive zero_budget permits exactly that many zero-byte sends; each one
   consumes one unit and calls spxn_send_idle(). Positive short sends advance
   immediately and do not consume the budget. */
int16_t spxn_send_all(const void *buf,
                      uint16_t len,
                      uint16_t zero_budget) SPXN_CALLEE;

#endif
