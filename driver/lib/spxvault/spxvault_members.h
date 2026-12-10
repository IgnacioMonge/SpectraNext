#ifndef SPXVAULT_MEMBERS_H
#define SPXVAULT_MEMBERS_H
#include "../../spxvault.h"
#include "../../spxn_rom.h"

#ifdef SPXVAULT_AGGREGATE
#define SPXVAULT_PRIVATE static
#else
#define SPXVAULT_PRIVATE
#endif

SPXVAULT_PRIVATE uint8_t spxvault_private_string(const char *text, uint8_t maximum);
SPXVAULT_PRIVATE uint8_t spxvault_private_range(const void *buffer, uint16_t length);
/* IX argument in spxn_regs.hl; module function in spxn_regs.a. */
SPXVAULT_PRIVATE int16_t spxvault_private_call(void);
int16_t spxvault_rom_call(void);
#endif
