#include "spxn_members.h"

SPXN_PRIVATE int16_t spxn_private_connect_stream(const uint8_t *ip4be, uint16_t port,
                              uint16_t selector)
{
    uint8_t fd;
    int16_t err = spxn_private_rom_socket(&fd, selector);

    if (err != SPXN_OK) return err;

    spxn_regs.a = fd;
    spxn_regs.de = (uint16_t)(uintptr_t)ip4be;
    spxn_regs.bc = port;
    if (spxn_private_rom_failed(spxn_rom_hlcall(ROM_CONNECT))) {
        spxn_private_rom_close(fd);
        return SPXN_EROM;
    }

    spxn_private_conn_fd = fd;
    spxn_private_state = ST_CONNECTED;
    return SPXN_OK;
}
