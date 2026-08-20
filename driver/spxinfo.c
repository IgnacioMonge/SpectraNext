/* Spectranext controller identity through SPECTRANEXT operation 7. */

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
