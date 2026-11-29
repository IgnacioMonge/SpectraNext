#include "spxcfg_members.h"

int16_t spxcfg_abandon(void)
{
    int16_t result;
    if (!spxcfg_private_state) return SPXN_EBADSTATE;
    result = spxcfg_private_call(0xFE0Bu);
    if (result == SPXN_OK) spxcfg_private_state = 0u;
    return result;
}
