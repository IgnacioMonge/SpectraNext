#include "spxudp_members.h"

int16_t spxudp_poll(struct spxudp_socket *socket) SPXN_FASTCALL
{
    uint8_t flags;
    uint8_t bits;

    if (!socket) return SPXN_EINVAL;
    if (!socket->open) return SPXN_EBADSTATE;

    socket->poll_in = 0u;
    spxn_regs.a = socket->fd;
    flags = spxn_rom_hlcall(ROM_POLLFD);
    if (flags & ROM_CARRY) return SPXN_EROM;
    if (flags & ROM_ZERO) return 0;

    bits = (uint8_t)spxn_regs.bc;
    if (bits & SPXN_POLLIN) socket->poll_in = 1u;
    return (int16_t)bits;
}
