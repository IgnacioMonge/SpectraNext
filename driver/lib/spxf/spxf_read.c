#include "spxf_members.h"

int16_t spxf_read(uint8_t fd, void *buf, uint16_t max) SPXN_CALLEE
{
    if (!buf || max > SPXN_MAX_IO_SIZE) return SPXN_EINVAL;
    if (!spxf_private_has_kind(fd, HANDLE_FILE)) return SPXF_EBADF;
    if (max == 0u) return 0;     /* XFS READ takes BC=0 as end of file */
    spxn_regs.a = fd;
    spxn_regs.de = (uint16_t)(uintptr_t)buf;    /* READ takes DE */
    spxn_regs.bc = max;
    if (spxf_private_rom_failed(spxn_rom_hlcall(ROM_READ))) {
        /* XFS reports end of file as carry with A = EOF ($21). */
        if (spxn_regs.a == ROM_ERR_EOF) return 0;
        return SPXN_EROM;
    }
    if (spxn_regs.bc > max) return SPXN_EPROTO;
    return (int16_t)spxn_regs.bc;
}
