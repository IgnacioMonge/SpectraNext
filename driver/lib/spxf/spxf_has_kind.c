#include "spxf_members.h"

SPXF_PRIVATE uint8_t spxf_private_has_kind(uint8_t handle, uint8_t kind)
{
    uint8_t i;
    for (i = 0; i < spxf_private_open_count; i++)
        if (spxf_private_open_handles[i] == handle && spxf_private_open_kinds[i] == kind) return 1u;
    return 0;
}
