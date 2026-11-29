#include "spxinfo_members.h"

int16_t spxinfo_version_present(char *out) SPXN_FASTCALL
{
    out[0] = '\0';
    spxn_regs.a = 15u;
    spxn_regs.hl = (uint16_t)(uintptr_t)out;
    if (spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY) return SPXN_ENOTSUP;
    out[SPXINFO_VERSION_SIZE - 1u] = '\0';
    return SPXN_OK;
}
