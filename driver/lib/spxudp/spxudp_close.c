#include "spxudp_members.h"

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
