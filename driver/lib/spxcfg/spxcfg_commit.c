#include "spxcfg_members.h"

int16_t spxcfg_commit(void)
{
    int16_t result;
    if (!spxcfg_private_state || spxcfg_private_state == 3u) return SPXN_EBADSTATE;
    result = spxcfg_private_call(0xFE07u);
    if (result == SPXN_OK) spxcfg_private_state = 0u;
    else if (result == SPXN_EROM) spxcfg_private_state = 3u;
    return result;
}
