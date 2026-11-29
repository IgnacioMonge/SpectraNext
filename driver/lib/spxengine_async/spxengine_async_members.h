#ifndef SPXENGINE_ASYNC_MEMBERS_H
#define SPXENGINE_ASYNC_MEMBERS_H

#include "../../spxengine_async.h"
#include "../../spxengine_internal.h"
#include "../../spxn_rom.h"

/* send: 0 accepted, negative local error. poll: 0 pending, 1 done,
   0x100|raw for a controller failure. Both preserve pages and caller IFF. */
extern int16_t spxengine_async_rom(uint8_t submit) SPXN_FASTCALL;
extern int16_t spxengine_async_detect(void);
extern void spxn_rom_error_set(uint8_t error) SPXN_FASTCALL;

#ifdef SPXENGINE_ASYNC_AGGREGATE
#define SPXENGINE_ASYNC_PRIVATE static
#else
#define SPXENGINE_ASYNC_PRIVATE
extern uint8_t spxengine_async_private_pending[2];
extern int16_t spxengine_async_private_completed[2];
extern int16_t spxengine_async_private_minus_three[2];
#endif

#endif
