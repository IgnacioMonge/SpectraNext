#include "spxn_members.h"

SPXN_PRIVATE int16_t spxn_private_rom_socket(uint8_t *fd, uint16_t selector)
{
    spxn_regs.bc = SOCK_STREAM;          /* C = type */
    spxn_regs.de = selector;
    if (spxn_private_rom_failed(spxn_rom_hlcall(ROM_SOCKET))) return SPXN_EROM;
    *fd = spxn_regs.a;
    return SPXN_OK;
}
