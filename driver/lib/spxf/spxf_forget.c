#include "spxf_members.h"

SPXF_PRIVATE int16_t spxf_private_forget(uint8_t handle, uint8_t kind)
{
    uint8_t i;

    for (i = 0; i < spxf_private_open_count; i++) {
        if (spxf_private_open_handles[i] == handle && spxf_private_open_kinds[i] == kind) {
            spxf_private_open_handles[i] = spxf_private_open_handles[spxf_private_open_count - 1];
            spxf_private_open_kinds[i] = spxf_private_open_kinds[spxf_private_open_count - 1];
            spxf_private_open_count--;
            return SPXN_OK;
        }
    }
    return SPXF_EBADF;
}
