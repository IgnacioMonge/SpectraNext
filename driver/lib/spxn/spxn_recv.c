#include "spxn_members.h"

int16_t spxn_recv(void *buf, uint16_t max) SPXN_CALLEE
{
    if (spxn_private_state < ST_CONNECTED) return SPXN_EBADSTATE;
    /* ROM RECV has no zero-length check: BC=0 reaches LDIR and copies
       64 KiB. Keep the poll grant for the next real read. */
    if (max == 0u) return 0;
    /* RECV blocks until data arrives, so it is only safe once poll has
       said there is some. */
    if (!spxn_private_poll_in) return SPXN_EPOLLIN;
    spxn_private_poll_in = 0;

    spxn_regs.a = spxn_private_conn_fd;
    spxn_regs.de = (uint16_t)(uintptr_t)buf;
    spxn_regs.bc = max;
    if (spxn_private_rom_failed(spxn_rom_hlcall(ROM_RECV))) return SPXN_EROM;
    if (spxn_regs.bc > max) return SPXN_EPROTO;

    return (int16_t)spxn_regs.bc;
}
