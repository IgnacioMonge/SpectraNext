#include "spxinfo_members.h"

#ifndef SPXINFO_STRING_ONLY
int16_t spxinfo_version(char *out) SPXN_FASTCALL
{
    if (!out) return SPXN_EINVAL;
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;

    return spxinfo_version_present(out);
}
#endif
