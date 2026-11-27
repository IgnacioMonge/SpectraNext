#include "spxf_members.h"

int16_t spxf_write(uint8_t fd, const void *buf, uint16_t len) SPXN_CALLEE
{
    if (!buf || len > SPXN_MAX_IO_SIZE) return SPXN_EINVAL;
    if (!spxf_private_has_kind(fd, HANDLE_FILE)) return SPXF_EBADF;
    spxn_regs.a = fd;
    spxn_regs.hl = (uint16_t)(uintptr_t)buf;    /* WRITE takes HL, not DE */
    spxn_regs.bc = len;
    if (spxf_private_rom_failed(spxn_rom_ixcall(ROM_WRITE))) return SPXN_EROM;
    if (spxn_regs.bc > len) return SPXN_EPROTO;
    return (int16_t)spxn_regs.bc;
}
