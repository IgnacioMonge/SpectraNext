#include "spxf_members.h"

int16_t spxf_opendir(const char *path) SPXN_FASTCALL
{
    uint8_t dir;

    if (spxf_private_path_bad(path, 255u)) return SPXN_EINVAL;
    if (spxf_private_open_count >= MAX_OPEN) return SPXF_EMAXOPEN;
    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    if (spxf_private_rom_failed(spxn_rom_ixcall(ROM_OPENDIR))) return SPXN_EROM;
    dir = spxn_regs.a;
    spxf_private_remember(dir, HANDLE_DIR);
    return (int16_t)dir;
}
