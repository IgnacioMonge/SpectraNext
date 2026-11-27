#include "spxf_members.h"

SPXF_PRIVATE void spxf_private_remember(uint8_t handle, uint8_t kind)
{
    if (spxf_private_open_count < MAX_OPEN) {
        spxf_private_open_handles[spxf_private_open_count] = handle;
        spxf_private_open_kinds[spxf_private_open_count] = kind;
        spxf_private_open_count++;
    }
}
