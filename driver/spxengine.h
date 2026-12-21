/* Optional Spectranext controller engine-call surface. */

#ifndef SPXENGINE_H
#define SPXENGINE_H

#include <stdint.h>

#include "spxn.h"

/* Controller mailbox capacities, including the terminating NUL. */
#define SPXENGINE_INPUT_CAPACITY     512u
#define SPXENGINE_LEGACY_INPUT_CAPACITY 128u
#define SPXENGINE_OUTPUT_CAPACITY    128u
#define SPXENGINE_OPERATION_CAPACITY 256u

/* PNG/JPEG to a 6912-byte Spectrum screen from 1.6-5fa04408. Pass to either
   engine entry point. Firmware without this engine returns EENGINE. */
#define SPXENGINE_IMAGE_SCR "image 256 192 scr resize=bilinear"

/* Public translations of the controller's raw int8_t engine errors. */
#define SPXENGINE_EENGINE    -30
#define SPXENGINE_EIO        -31
#define SPXENGINE_EJSON      -32
#define SPXENGINE_EJSONPATH  -33
#define SPXENGINE_ENONSCALAR -34
#define SPXENGINE_EARGV      -35
#define SPXENGINE_EREMOTE    -36
#define SPXENGINE_EARCHIVE   -37  /* invalid ZIP or missing/ambiguous member */
#define SPXENGINE_ERATELIMIT -38  /* remote HTTP 429 */

/* Run one controller engine operation.
 *
 * input is "N:path" for mount slot N=0..3, or a path without a prefix, which
 * uses the current slot (rm accepts only that form). output is an unprefixed
 * path on the local XFS overlay. New files go to USB when available, else RAM.
 * operation is an
 * argv-shaped command of at most 32 arguments; single quotes group an
 * argument. Engines: "jsonpath" (alias "json"), "xpath" (each expression is
 * one output column), "cp" / "cp OFFSET LENGTH" (deletes the output first,
 * so copy to a fresh temporary and rename), "rm" (a missing file is
 * success) and "lz4". Firmware from 1.6 also accepts "zip list" and
 * "zip extract 'member'" and the image engine (see SPXENGINE_IMAGE_SCR).
 * Raw -3 maps to SPXENGINE_EARCHIVE for zip, SPXENGINE_EARGV for
 * cp/rm/lz4/image, and SPXENGINE_EJSON for the parsers.
 * Input may contain up to 511 bytes on reviewed 2.0/2.1 firmware, or 127 on
 * earlier firmware. Longer legacy input returns EINVAL without an engine
 * command. Raw -8 maps to SPXENGINE_ERATELIMIT. All three strings are
 * copied by the ROM into fixed controller mailboxes, so this wrapper rejects
 * unterminated or overlong values before touching the ROM.
 *
 * On controller failure, the translated SPXENGINE_* result is returned and
 * spxn_rom_error() retains the original raw byte.
 */
int16_t spxengine_call(const char *input, const char *output,
                       const char *operation) SPXN_CALLEE;

#endif
