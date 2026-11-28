#include "spxf_members.h"

int16_t spxf_telldir(uint8_t dir, struct spxf_dirpos *pos) SPXN_CALLEE
{
    return spxf_private_dirpos(dir, pos, 0);
}
