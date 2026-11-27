#include "spxudp_members.h"

SPXUDP_PRIVATE int16_t spxudp_private_datagram_io(struct spxudp_socket *socket, void *buffer,
                           uint16_t length, struct spxudp_endpoint *endpoint,
                           uint16_t rom_call, uint8_t receive)
{
    if (!socket || (!buffer && length != 0u) || !endpoint) return SPXN_EINVAL;
    if (length >= 2048u) return SPXUDP_EINVAL;
    if (!socket->open) return SPXN_EBADSTATE;
    if (receive) {
        /* ROM RECVFROM has no zero-length check (64 KiB LDIR). */
        if (length == 0u) return 0;
        if (!socket->poll_in) return SPXN_EPOLLIN;
        socket->poll_in = 0u;
    }

    spxn_regs.a = socket->fd;
    spxn_regs.de = (uint16_t)(uintptr_t)buffer;
    spxn_regs.bc = length;
    spxn_regs.hl = (uint16_t)(uintptr_t)endpoint;
    if (spxn_rom_ixcall(rom_call) & ROM_CARRY) return SPXN_EROM;
    if (spxn_regs.bc > length) return SPXN_EPROTO;
    return (int16_t)spxn_regs.bc;
}
