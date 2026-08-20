/* Optional Spectranext controller engine-call surface. */

#ifndef SPXENGINE_H
#define SPXENGINE_H

#include <stdint.h>

#include "spxn.h"

/* Controller mailbox capacities, including the terminating NUL. */
#define SPXENGINE_INPUT_CAPACITY     128u
#define SPXENGINE_OUTPUT_CAPACITY    128u
#define SPXENGINE_OPERATION_CAPACITY 256u

/* Public translations of the controller's raw int8_t engine errors. */
#define SPXENGINE_EENGINE    -30
#define SPXENGINE_EIO        -31
#define SPXENGINE_EJSON      -32
#define SPXENGINE_EJSONPATH  -33
#define SPXENGINE_ENONSCALAR -34
#define SPXENGINE_EARGV      -35
#define SPXENGINE_EREMOTE    -36

/* Run one controller engine operation.
 *
 * input must be "N:path" for mount slot N=0..3. output is a path on the
 * controller RAM XFS and must not carry a mount prefix. operation is an
 * argv-shaped command such as "jsonpath $.answer". All three strings are
 * copied by the ROM into fixed controller mailboxes, so this wrapper rejects
 * unterminated or overlong values before touching the ROM.
 *
 * On controller failure, the translated SPXENGINE_* result is returned and
 * spxn_rom_error() retains the original raw byte.
 */
int16_t spxengine_call(const char *input, const char *output,
                       const char *operation) SPXN_CALLEE;

#endif
