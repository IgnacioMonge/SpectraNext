#include "spxcfg_members.h"

int16_t spxcfg_set_string(uint8_t item, const char *value) SPXN_CALLEE
{
    uint16_t length, limit = SPXCFG_STRING_SIZE;
    if (item >= 0x40u || !value) return SPXN_EINVAL;
#ifndef SPXN_HOST
    if ((uint16_t)(uintptr_t)value < 0x4000u) return SPXN_EINVAL;
    if ((uint16_t)(uintptr_t)value > 0xFF01u)
        limit = (uint16_t)(0u - (uint16_t)(uintptr_t)value);
#endif
    if (!value[0]) return SPXN_EINVAL;
    for (length = 1u; length < limit && value[length]; ++length) {}
    if (length == limit) return SPXN_EINVAL;
    if (spxcfg_private_state != 2u) return SPXN_EBADSTATE;
    spxn_regs.a = item;
    spxn_regs.de = (uint16_t)(uintptr_t)value;
    return spxcfg_private_call(0xFE0Au);
}
