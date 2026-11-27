#include "spxf_members.h"

int16_t spxf_close(uint8_t fd) SPXN_FASTCALL
{
    if (!spxf_private_has_kind(fd, HANDLE_FILE)) return SPXF_EBADF;
    (void)spxf_private_forget(fd, HANDLE_FILE);

    spxn_regs.a = fd;
    /* A failed close still forgets the handle: it is unusable either way
       and reusing it would be worse than leaking it. */
    if (spxf_private_rom_failed(spxn_rom_hlcall(ROM_VCLOSE))) return SPXN_EROM;
    return SPXN_OK;
}
