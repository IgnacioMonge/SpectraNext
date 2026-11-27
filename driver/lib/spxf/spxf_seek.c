#include "spxf_members.h"

int16_t spxf_seek(uint8_t fd, int32_t offset, uint8_t whence,
                  uint32_t *position) SPXN_CALLEE
{
    uint32_t bits;

    if (!position || whence > SPXF_SEEK_END) return SPXN_EINVAL;
    if (!spxf_private_has_kind(fd, HANDLE_FILE)) return SPXF_EBADF;

    bits = (uint32_t)offset;
    spxn_regs.a = fd;
    spxn_regs.bc = whence;                  /* C = whence, B = 0 */
    spxn_regs.de = (uint16_t)(bits >> 16);  /* signed offset, high word */
    spxn_regs.hl = (uint16_t)bits;          /* signed offset, low word */
    if (spxf_private_rom_failed(spxn_rom_ixcall(ROM_LSEEK))) return SPXN_EROM;

    *position = ((uint32_t)spxn_regs.de << 16) | spxn_regs.hl;
    return SPXN_OK;
}
