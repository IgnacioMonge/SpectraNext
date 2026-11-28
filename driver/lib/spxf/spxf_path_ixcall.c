#include "spxf_members.h"

SPXF_PRIVATE int16_t spxf_private_path_ixcall(const char *path, uint16_t rom)
{
    if (spxf_private_path_bad(path, 255u)) return SPXN_EINVAL;
    spxf_private_prime_mount(path);
    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    if (spxf_private_rom_failed(spxn_rom_ixcall(rom))) return SPXN_EROM;
    return SPXN_OK;
}
