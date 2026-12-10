#include "spxvault_members.h"

SPXVAULT_PRIVATE int16_t spxvault_private_call(void)
{
#ifdef SPXN_ROM_HELD
    if (spxn_rom_held) return SPXVAULT_UNAVAILABLE;
#endif
    if (spxn_rom_detect() != 1) return SPXVAULT_UNAVAILABLE;
    return spxvault_rom_call();
}
