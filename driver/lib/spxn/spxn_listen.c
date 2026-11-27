#include "spxn_members.h"

int16_t spxn_listen(uint16_t port) SPXN_FASTCALL
{
    uint8_t fd;
    int16_t err;

    if (spxn_private_state != ST_CLOSED) return SPXN_EBADSTATE;
    if (spxn_detect() != 1) return SPXN_ENOTSUP;

    err = spxn_private_rom_socket(&fd, 0u);
    if (err != SPXN_OK) return err;

    spxn_regs.a = fd;
    spxn_regs.de = port;                 /* host order; the ROM htons */
    if (spxn_private_rom_failed(spxn_rom_hlcall(ROM_BIND))) {
        spxn_private_rom_close(fd);
        return SPXN_EROM;
    }

    spxn_regs.a = fd;
    if (spxn_private_rom_failed(spxn_rom_hlcall(ROM_LISTEN))) {
        spxn_private_rom_close(fd);
        return SPXN_EROM;
    }

    spxn_private_listen_fd = fd;
    spxn_private_have_listen = 1;
    spxn_private_state = ST_LISTENING;
    return SPXN_OK;
}
