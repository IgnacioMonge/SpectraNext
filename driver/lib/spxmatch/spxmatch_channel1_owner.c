#include "spxmatch_members.h"

#ifdef SPXMATCH_CHANNEL1
uint8_t spxn_channel1_owner = 2u;
#if !defined(SPXMATCH_AGGREGATE) && !defined(SPXN_HOST)
/* The held-byte alias retains this owner without another load or byte. */
void spxmatch_channel1_alias(void) __naked
{
    __asm
    EXTERN _spxn_rom_held
    PUBLIC _spxmatch_channel1_held
    defc _spxmatch_channel1_held = _spxn_rom_held
    __endasm;
}
#endif
#endif
