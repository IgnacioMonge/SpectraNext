#ifndef SPXCFG_MEMBERS_H
#define SPXCFG_MEMBERS_H

#include "../../spxcfg.h"
#include "../../spxinfo.h"
#include "../../spxn_rom.h"

#ifdef SPXCFG_AGGREGATE
#define SPXCFG_PRIVATE static
#else
#define SPXCFG_PRIVATE
extern uint8_t spxcfg_private_state;
#endif

/* 0 idle, 1 owns RAM copy, 2 section selected, 3 failed commit: abandon only. */
SPXCFG_PRIVATE int16_t spxcfg_private_call(uint16_t function);
int16_t spxcfg_rom_get(void);

#endif
