#include "spxn_members.h"

int16_t spxn_send(const void *buf, uint16_t len) SPXN_CALLEE
{
    if (spxn_private_state < ST_CONNECTED) return SPXN_EBADSTATE;
    /* The firmware queues the TX copy and reports $0800 free at once, so a
       back-to-back 2047-byte SEND can overwrite unsent bytes. 1 KiB per
       call leaves the worker milliseconds instead of ~0.1 ms. */
    if (len > SPXN_SEND_MAX) len = SPXN_SEND_MAX;

    spxn_regs.a = spxn_private_conn_fd;
    spxn_regs.de = (uint16_t)(uintptr_t)buf;
    spxn_regs.bc = len;
    if (spxn_private_rom_failed(spxn_rom_hlcall(ROM_SEND))) return SPXN_EROM;
    if (spxn_regs.bc > len) return SPXN_EPROTO;

    /* Short send is success. The caller sends the rest. */
    return (int16_t)spxn_regs.bc;
}
