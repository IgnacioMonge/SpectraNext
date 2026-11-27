#include "spxn_members.h"

int16_t spxn_internal_require_closed(void)
{
    return spxn_private_state == ST_CLOSED ? SPXN_OK : SPXN_EBADSTATE;
}
