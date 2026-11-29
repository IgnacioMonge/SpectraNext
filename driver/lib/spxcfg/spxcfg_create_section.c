#include "spxcfg_members.h"

int16_t spxcfg_create_section(uint16_t section) SPXN_FASTCALL
{
    int16_t result;
    if (section == 0xFFFFu) return SPXN_EINVAL;
    if (!spxcfg_private_state || spxcfg_private_state == 3u) return SPXN_EBADSTATE;
    spxcfg_private_state = 1u;
    spxn_regs.de = section;
    result = spxcfg_private_call(0xFE06u);
    if (result == SPXN_OK) spxcfg_private_state = 2u;
    return result;
}
