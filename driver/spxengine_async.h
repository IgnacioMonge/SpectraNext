/* Optional nonblocking engine calls. Default channel is 1. */
#ifndef SPXENGINE_ASYNC_H
#define SPXENGINE_ASYNC_H

#include "spxengine.h"

#define SPXENGINE_PENDING 0
#define SPXENGINE_DONE    1

/* Same strings, bounds and translated engine errors as spxengine_call().
 * Submit returns SPXN_OK when accepted, SPXN_EBADSTATE while this or another
 * request owns channel 1, EINVAL for invalid strings, or ENOTSUP for unknown
 * controller layouts. Strings are copied before return and may then change.
 * Firmware with the reviewed 1.4--1.6 or 2.0/2.1 controller bridge is supported; older
 * or changed bridges are rejected by a non-mutating code-signature check.
 * The successful layout check is cached for this program's lifetime; restart
 * the program after any controller firmware replacement.
 *
 * Direct-source builds link spxengine.c, spxengine_async.c, spxengine_async_rom.asm
 * and the standard ROM bridge. Archive builds share the firmware classifier. No extra
 * build define. This module reserves channel 1; linking SPXMATCH_CHANNEL1
 * deliberately fails with a duplicate spxn_channel1_owner symbol. Default
 * channel-0 matchmaking and synchronous controller calls remain independent.
 * Respect matchmaking's channel-0 exclusion separately while it is busy.
 * Foreground only, non-reentrant. Code, strings and stack are in $4000+.
 * Ordinary calls restore paging and IFF; SPXN_ROM_HELD keeps the caller's
 * existing mapped/DI window, as for spxn_rom.asm (define both consistently).
 */
int16_t spxengine_async(const char *input, const char *output,
                        const char *operation) SPXN_CALLEE;

/* One bounded status read: PENDING, DONE, or a negative SPXN_/SPXENGINE_
 * error. Before an accepted submit: EBADSTATE. A completed result is cached
 * until the next accepted submit; channel 0 never invalidates it. Raw engine
 * errors update spxn_rom_error(). No wait, timeout, cancellation or reset:
 * if a caller's own deadline expires, keep polling before reusing channel 1.
 */
int16_t spxengine_result(void);

/* Explicit channel selection (0 or 1); old entry points select channel 1.
 * Each channel retains its own pending state and completed result. Channel 0
 * requires exclusive use: until result collection, do not call synchronous
 * engines, matchmaking, or other controller services on channel 0. Channel 1
 * retains the link-time exclusion of SPXMATCH_CHANNEL1. The caller must also
 * prevent external/raw users from replacing either channel's request.
 * Input capacity is 512 bytes on the reviewed 2.0/2.1 bridge and 128 on legacy
 * bridges; output and operation retain their existing capacities.
 */
int16_t spxengine_async_on(uint8_t channel, const char *input,
                           const char *output, const char *operation) SPXN_CALLEE;
int16_t spxengine_result_on(uint8_t channel) SPXN_FASTCALL;

#endif
