#include "spxf_members.h"

int16_t spxf_seekdir(uint8_t dir, const struct spxf_dirpos *pos) SPXN_CALLEE
{
    return spxf_private_dirpos(dir, pos, 1);
}
