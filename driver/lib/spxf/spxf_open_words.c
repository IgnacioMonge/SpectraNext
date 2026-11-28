#include "spxf_members.h"

SPXF_PRIVATE int16_t spxf_private_open_words(const char *path, uint16_t flags, uint16_t mode)
{
    uint8_t fd;
    uint8_t bad = spxf_private_path_bad(path, 127u);

    /* Only positively identified TNFS avoids XFS's 128-byte name field. */
    if (bad && (bad != SPXF_PATH_LONG || !spxn_rom_tnfs_path(path))) return SPXN_EINVAL;
    /* Refuse before the ROM does, so the caller gets a reason rather
       than a generic carry. */
    if (spxf_private_open_count >= MAX_OPEN) return SPXF_EMAXOPEN;

    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    spxn_regs.de = flags;
    spxn_regs.bc = mode;
    if (spxf_private_rom_failed(spxn_rom_ixcall(ROM_OPEN))) return SPXN_EROM;

    fd = spxn_regs.a;
    spxf_private_remember(fd, HANDLE_FILE);
    return (int16_t)fd;
}
