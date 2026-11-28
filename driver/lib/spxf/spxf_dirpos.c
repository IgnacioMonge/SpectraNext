#include "spxf_members.h"

SPXF_PRIVATE int16_t spxf_private_dirpos(uint8_t dir, const struct spxf_dirpos *pos, uint8_t seek)
{
    if (!pos) return SPXN_EINVAL;
    if (!spxf_private_has_kind(dir, HANDLE_DIR)) return SPXF_EBADF;
    spxn_regs.a = dir;
    spxn_regs.de = 0;  /* READDIR cursor mode */
    spxn_regs.hl = (uint16_t)(uintptr_t)pos;
    spxn_regs.bc = seek;
    return spxf_private_rom_failed(spxn_rom_ixcall(ROM_READDIR)) ? SPXN_EROM : SPXN_OK;
}
