#include "spxinfo_members.h"
#include <string.h>

int16_t spxinfo_engine_command(void)
{
    char version[SPXINFO_VERSION_SIZE];
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;
    if (spxinfo_version_present(version) == SPXN_OK &&
        strcmp(version, "2.0-79607872") == 0) return 22;
    return 6;
}
