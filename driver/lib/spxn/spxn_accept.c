#include "spxn_members.h"

#ifndef SPXN_OMIT_ACCEPT
int16_t spxn_accept(void)
{
    if (spxn_private_state != ST_LISTENING) return SPXN_EBADSTATE;

#ifdef SPXN_ACCEPT_PROOF
    /* Keep the completed low-level discriminator isolated: its assembly owns
       the sole ACCEPT call and its static gate depends on that property. */
    return SPXN_ENOTSUP;
#else
    spxn_regs.a = spxn_private_listen_fd;
    if (spxn_private_rom_failed(spxn_rom_hlcall(ROM_ACCEPT))) return SPXN_EROM;

    spxn_private_conn_fd = spxn_regs.a;
    spxn_private_state = ST_CONNECTED;
    return SPXN_OK;
#endif
}
#endif
