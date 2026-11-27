#include "spxf_members.h"

int16_t spxf_closedir(uint8_t dir) SPXN_FASTCALL
{
    if (!spxf_private_has_kind(dir, HANDLE_DIR)) return SPXF_EBADF;
    (void)spxf_private_forget(dir, HANDLE_DIR);

    spxn_regs.a = dir;
    if (spxf_private_rom_failed(spxn_rom_hlcall(ROM_CLOSEDIR))) return SPXN_EROM;
    return SPXN_OK;
}
