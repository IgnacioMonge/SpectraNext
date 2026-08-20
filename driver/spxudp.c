#include "spxudp.h"

#include "spxn_rom.h"

typedef char spxudp_endpoint_must_be_8_bytes[
    sizeof(struct spxudp_endpoint) == 8u ? 1 : -1
];

int16_t spxudp_open(struct spxudp_socket *socket) SPXN_FASTCALL
{
    uint8_t flags;

    if (!socket) return SPXN_EINVAL;
    socket->open = 0u;
    socket->poll_in = 0u;
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;

    spxn_regs.bc = SOCK_DGRAM;
    flags = spxn_rom_hlcall(ROM_SOCKET);
    if (flags & ROM_CARRY) return SPXN_EROM;

    socket->fd = spxn_regs.a;
    socket->open = 1u;
    socket->poll_in = 0u;
    return SPXN_OK;
}

int16_t spxudp_sendto(struct spxudp_socket *socket, const void *buffer,
                      uint16_t length,
                      const struct spxudp_endpoint *destination) SPXN_CALLEE
{
    if (!socket || (!buffer && length != 0u) || !destination) return SPXN_EINVAL;
    if (length >= 2048u) return SPXUDP_EINVAL;
    if (!socket->open) return SPXN_EBADSTATE;

    spxn_regs.a = socket->fd;
    spxn_regs.de = (uint16_t)(uintptr_t)buffer;
    spxn_regs.bc = length;
    spxn_regs.hl = (uint16_t)(uintptr_t)destination;
    if (spxn_rom_ixcall(ROM_SENDTO) & ROM_CARRY) return SPXN_EROM;
    if (spxn_regs.bc > length) return SPXN_EPROTO;
    return (int16_t)spxn_regs.bc;
}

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

int16_t spxudp_recvfrom(struct spxudp_socket *socket, void *buffer,
                        uint16_t maximum,
                        struct spxudp_endpoint *source) SPXN_CALLEE
{
    if (!socket || (!buffer && maximum != 0u) || !source) return SPXN_EINVAL;
    if (maximum >= 2048u) return SPXUDP_EINVAL;
    if (!socket->open) return SPXN_EBADSTATE;
    if (!socket->poll_in) return SPXN_EPOLLIN;
    socket->poll_in = 0u;

    spxn_regs.a = socket->fd;
    spxn_regs.de = (uint16_t)(uintptr_t)buffer;
    spxn_regs.bc = maximum;
    spxn_regs.hl = (uint16_t)(uintptr_t)source;
    if (spxn_rom_ixcall(ROM_RECVFROM) & ROM_CARRY) return SPXN_EROM;
    if (spxn_regs.bc > maximum) return SPXN_EPROTO;
    return (int16_t)spxn_regs.bc;
}

void spxudp_close(struct spxudp_socket *socket) SPXN_FASTCALL
{
    if (!socket) return;
    if (socket->open) {
        spxn_regs.a = socket->fd;
        (void)spxn_rom_hlcall(ROM_CLOSE);
    }
    socket->open = 0u;
    socket->poll_in = 0u;
}
