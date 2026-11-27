#include "spxudp_members.h"

int16_t spxudp_open(struct spxudp_socket *socket) SPXN_FASTCALL
{
    uint8_t flags;

    if (!socket) return SPXN_EINVAL;
    socket->open = 0u;
    socket->poll_in = 0u;
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;

    spxn_regs.bc = SOCK_DGRAM;
    spxn_regs.de = 0u;                   /* D = $FF would make E a backend selector */
    flags = spxn_rom_hlcall(ROM_SOCKET);
    if (flags & ROM_CARRY) return SPXN_EROM;

    socket->fd = spxn_regs.a;
    socket->open = 1u;
    return SPXN_OK;
}
