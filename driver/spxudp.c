#include "spxudp.h"

#include "spxn_rom.h"

typedef char spxudp_endpoint_must_be_8_bytes[
    sizeof(struct spxudp_endpoint) == 8u ? 1 : -1
];

static int16_t datagram_io(struct spxudp_socket *socket, void *buffer,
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

int16_t spxudp_sendto(struct spxudp_socket *socket, const void *buffer,
                      uint16_t length,
                      const struct spxudp_endpoint *destination) SPXN_CALLEE
{
    return datagram_io(socket, (void *)buffer, length,
                       (struct spxudp_endpoint *)destination,
                       ROM_SENDTO, 0u);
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
    return datagram_io(socket, buffer, maximum, source, ROM_RECVFROM, 1u);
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
