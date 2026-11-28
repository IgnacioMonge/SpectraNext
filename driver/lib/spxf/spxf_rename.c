#include "spxf_members.h"

int16_t spxf_rename(const char *source, const char *destination) SPXN_CALLEE
{
    uint8_t source_bad = spxf_private_path_bad(source, 127u);
    uint8_t destination_bad = spxf_private_path_bad(destination, 127u);

    /* RENAME does not parse an N: prefix on its destination. */
    if (source_bad == SPXF_PATH_INVALID || destination_bad == SPXF_PATH_INVALID || destination[1] == ':')
        return SPXN_EINVAL;
    if ((source_bad || destination_bad) && !spxn_rom_tnfs_path(source))
        return SPXN_EINVAL;
    spxf_private_prime_mount(source);
    spxn_regs.hl = (uint16_t)(uintptr_t)source;
    spxn_regs.de = (uint16_t)(uintptr_t)destination;
    if (spxf_private_rom_failed(spxn_rom_ixcall(ROM_RENAME))) return SPXN_EROM;
    return SPXN_OK;
}
