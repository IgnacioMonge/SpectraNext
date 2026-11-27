#include "spxn_members.h"

int16_t spxn_poll(void)
{
    uint8_t fd;
    uint8_t flags;
    uint8_t bits;

    if (spxn_private_state == ST_LISTENING) fd = spxn_private_listen_fd;
    else if (spxn_private_state >= ST_CONNECTED) fd = spxn_private_conn_fd;
    else return SPXN_EBADSTATE;

    spxn_private_poll_in = 0;
    spxn_regs.a = fd;
    flags = spxn_rom_hlcall(ROM_POLLFD);
    if (spxn_private_rom_failed(flags)) return SPXN_EROM;
    if (flags & ROM_ZERO) return 0;      /* nothing ready */

    bits = (uint8_t)(spxn_regs.bc & 0xFFu);
    /* POLLFD does not clear CON; stale connection notices must not prevent idle. */
    if (spxn_private_state >= ST_CONNECTED) bits &= (uint8_t)~SPXN_POLLCON;
    if (spxn_private_state >= ST_CONNECTED && (bits & SPXN_POLLIN)) spxn_private_poll_in = 1;
    return (int16_t)bits;
}
