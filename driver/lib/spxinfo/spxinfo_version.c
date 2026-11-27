#include "../../spxinfo.h"
#include "../../spxn_rom.h"

#ifndef SPXINFO_STRING_ONLY
int16_t spxinfo_version(char *out) SPXN_FASTCALL
{
    if (!out) return SPXN_EINVAL;
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;

    out[0] = '\0';
    spxn_regs.a = 15u;
    spxn_regs.hl = (uint16_t)(uintptr_t)out;
    if ((spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY) != 0u)
        return SPXN_ENOTSUP;
    out[SPXINFO_VERSION_SIZE - 1u] = '\0';
    return SPXN_OK;
}
#endif
