/* Optional configuration-module transactions. Foreground, Spectrum RAM only;
   do not use concurrently with firmware menus or another config-module user.
   Only the bounded getter supports an active SPXN_ROM_HELD burst; other calls
   use MODULECALL, which owns its paging. */
#ifndef SPXCFG_H
#define SPXCFG_H

#include "spxn.h"

#define SPXCFG_STRING_SIZE 255u
#define SPXCFG_STRING_MAX 254u
#define SPXCFG_ENOITEM -24

/* One module-wide transaction. copy() requires idle and reviewed firmware
   identity 1.5-540277fd or 2.0-79607872. It copies flash to cartridge RAM; it writes no
   flash. Close every copied transaction with commit() or abandon(). */
int16_t spxcfg_copy(void);

/* Select an existing section, or select/create one in the RAM copy. $FFFF
   is reserved. A failed ROM selection revokes previous item-access permission. */
int16_t spxcfg_find_section(uint16_t section) SPXN_FASTCALL;
int16_t spxcfg_create_section(uint16_t section) SPXN_FASTCALL;

/* Requires a selected section, item $00..$3F, a writable output of at least
   SPXCFG_STRING_SIZE bytes, and capacity >= SPXCFG_STRING_SIZE. The bounded
   reader validates configuration, section, record and string bounds before
   copying, including empty values. No firmware string getter is dispatched.
   Missing items return SPXCFG_ENOITEM; oversized, unterminated or malformed
   records return SPXN_EPROTO. Destination must fit entirely in $4000..$FFFF.
   After argument validation, failures leave out[0] NUL. */
int16_t spxcfg_get_string(uint8_t item, char *out, uint16_t capacity) SPXN_CALLEE;

/* Set 1..254 bytes plus NUL in the RAM copy, entirely within $4000..$FFFF.
   Empty/unterminated values and a range that would wrap are
   rejected before the module: its zero-length LDIR would copy 64 KiB. */
int16_t spxcfg_set_string(uint8_t item, const char *value) SPXN_CALLEE;

/* commit() explicitly writes flash. Success ends the transaction; failure
   retains ownership only for abandon(): edits, selection and another commit
   are rejected. abandon() discards RAM edits without flash writes; a failure
   retains ownership for retry. Either call requires an owned transaction.
   The module owns persistent settings: choose a product-specific section and
   change only settings the application is authorized to change. */
int16_t spxcfg_commit(void);
int16_t spxcfg_abandon(void);

#endif
