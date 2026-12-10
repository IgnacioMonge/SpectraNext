/* Optional named Vault API. Foreground only, ordinary Spectrum RAM only.
   Names share one cartridge namespace: use a product-specific prefix.
   Read/write/delete/request use the firmware's player approval flow. The
   caller owns returned secrets and must clear them when no longer needed.
   MODULECALL owns paging; an active SPXN_ROM_HELD burst is unsupported. */
#ifndef SPXVAULT_H
#define SPXVAULT_H

#include "spxn.h"

#define SPXVAULT_MAX_VALUE 3778u
#define SPXVAULT_NAME_MAX 31u
#define SPXVAULT_DESCRIPTION_MAX 79u
#define SPXVAULT_CANCELLED (-1)
#define SPXVAULT_MISSING (-2)
#define SPXVAULT_CAPACITY (-3)
#define SPXVAULT_FULL (-4)
#define SPXVAULT_UNAVAILABLE (-5)
#define SPXVAULT_INVALID (-6)
#define SPXVAULT_STORAGE (-7)

/* Names are 1..31 printable ASCII bytes plus NUL. Complete strings and
   buffers must fit in $4000..$FFFF; even a zero-length buffer needs a valid
   RAM pointer. Destination capacity may exceed SPXVAULT_MAX_VALUE; the
   module reports FULL for a write too large to store. Read/request return
   the full byte count (no NUL appended); write/delete return zero. Negative results
   use SPXVAULT_*, not SPXN_*. Outputs on module errors are firmware-owned. */
int16_t spxvault_read(const char *name, void *out, uint16_t capacity) SPXN_CALLEE;
int16_t spxvault_write(const char *name, const void *source, uint16_t length) SPXN_CALLEE;
/* Description is 1..79 printable ASCII bytes plus NUL. Approval saves the
   imported value under name and returns its bytes to out. */
int16_t spxvault_request(const char *name, const char *description, void *out,
                         uint16_t capacity) SPXN_CALLEE;
/* Presence returns 1/0, with no player interaction. */
int16_t spxvault_exists(const char *name) SPXN_FASTCALL;
int16_t spxvault_delete(const char *name) SPXN_FASTCALL;

#endif
