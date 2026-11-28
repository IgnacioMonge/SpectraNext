#include "spxf_members.h"

#ifdef SPXF_ENABLE_STAT
int16_t spxf_stat(const char *path, struct spxf_stat *out,
                  uint8_t *raw) SPXN_CALLEE
{
    /* include/stat.inc: mode 0, uid 2, gid 4, size 6, atime 10,
       mtime 14, ctime 18. Not static-hidden, so a host test can play the
       ROM's part and write into it. */
    uint8_t i;
    if (spxf_private_path_bad(path, 255u) || !out || !raw) return SPXN_EINVAL;

    for (i = 0; i < SPXF_STAT_FIXED_SIZE; i++) raw[i] = 0;

    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    spxn_regs.de = (uint16_t)(uintptr_t)raw;
    if (spxf_private_rom_failed(spxn_rom_ixcall(ROM_STAT))) return SPXN_EROM;

    out->mode = (uint16_t)(raw[0] | (raw[1] << 8));
    out->size = (uint32_t)raw[6] | ((uint32_t)raw[7] << 8) |
                ((uint32_t)raw[8] << 16) | ((uint32_t)raw[9] << 24);
    out->mtime = (uint32_t)raw[14] | ((uint32_t)raw[15] << 8) |
                 ((uint32_t)raw[16] << 16) | ((uint32_t)raw[17] << 24);
    return SPXN_OK;
}
#endif
