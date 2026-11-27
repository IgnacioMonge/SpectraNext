#include "spxwifi_members.h"

int16_t spxwifi_scan(void)
{
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;
    spxn_regs.a = 1u;
    if (spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY) return SPXN_EROM;
    return (int16_t)spxn_regs.a;
}
