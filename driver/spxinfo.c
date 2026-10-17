/* Spectranext controller diagnostics through SPECTRANEXT operations 7, 15
   and 21. */

#include "spxinfo.h"
#include "spxn_rom.h"

#ifndef SPXINFO_STRING_ONLY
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

#endif

int16_t spxinfo_string(uint8_t id, char *out, uint8_t capacity) SPXN_CALLEE
{
    if (!out || !capacity) return SPXN_EINVAL;
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;

    spxn_regs.a = 21u;
    spxn_regs.bc = (uint16_t)(((uint16_t)capacity << 8) | id);
    spxn_regs.hl = (uint16_t)(uintptr_t)out;
    if ((spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY) != 0u) {
        /* Older firmware leaves out untouched; 1.2 may leave a truncated copy. */
        out[0] = '\0';
        return SPXN_EROM;
    }
    out[capacity - 1u] = '\0';
    return SPXN_OK;
}
