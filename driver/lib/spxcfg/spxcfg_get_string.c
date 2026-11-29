#include "spxcfg_members.h"

int16_t spxcfg_get_string(uint8_t item, char *out, uint16_t capacity) SPXN_CALLEE
{
    if (item >= 0x40u || !out || capacity < SPXCFG_STRING_SIZE)
        return SPXN_EINVAL;
#ifndef SPXN_HOST
    if ((uint16_t)(uintptr_t)out < 0x4000u ||
        (uint16_t)(uintptr_t)out > 0xFF01u) return SPXN_EINVAL;
#endif
    out[0] = '\0';
    if (spxcfg_private_state != 2u) return SPXN_EBADSTATE;
    spxn_regs.a = item;
    spxn_regs.de = (uint16_t)(uintptr_t)out;
    return spxcfg_rom_get();
}
