#include "spxwifi_members.h"

int16_t spxwifi_disconnect(void)
{
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;
    spxn_regs.a = 4u;
    if (spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY) return SPXN_EROM;
    return SPXN_OK;
}
