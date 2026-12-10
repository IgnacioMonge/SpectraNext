#include "spxcfg_members.h"
#include "../spxinfo/spxinfo_members.h"
#include <string.h>

int16_t spxcfg_copy(void)
{
    int16_t result;
    char version[SPXINFO_VERSION_SIZE];
    if (spxcfg_private_state) return SPXN_EBADSTATE;
    if (spxinfo_version(version) != SPXN_OK ||
        (strcmp(version, "1.5-540277fd") && !spxinfo_reviewed_2x(version)))
        return SPXN_ENOTSUP;
    result = spxcfg_private_call(0xFE01u);
    if (result == SPXN_OK) spxcfg_private_state = 1u;
    return result;
}
