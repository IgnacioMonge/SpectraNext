/* Spectranext controller diagnostics through SPECTRANEXT operations 7 and 15. */

#include "spxinfo.h"
#include "spxn_rom.h"

int16_t spxinfo_read(struct spxinfo *out) SPXN_FASTCALL
{
    if (!out) return SPXN_EINVAL;
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;

    out->status = 0u;
    out->text[0] = '\0';
    out->text[SPXINFO_TEXT_SIZE - 1u] = '\0';

    spxn_regs.a = 7u;
    spxn_regs.hl = (uint16_t)(uintptr_t)out->text;
    if ((spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY) != 0u)
        return SPXN_EROM;

    out->status = spxn_regs.a;
    out->text[SPXINFO_TEXT_SIZE - 1u] = '\0';
    return SPXN_OK;
}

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
