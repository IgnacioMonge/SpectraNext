#include "spxf_members.h"

int16_t spxf_commit(const char *path) SPXN_FASTCALL
{
    uint8_t bad = spxf_private_path_bad(path, 253u);

    /* CHMOD places its mode word after the 254-byte XFS name field. */
    if (bad && (bad != SPXF_PATH_LONG || !spxn_rom_tnfs_path(path))) return SPXN_EINVAL;
    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    spxn_regs.de = SPXF_COMMIT;
    if (spxf_private_rom_failed(spxn_rom_ixcall(ROM_CHMOD))) return SPXN_EROM;
    return SPXN_OK;
}
