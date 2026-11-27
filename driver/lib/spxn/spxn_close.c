#include "spxn_members.h"

void spxn_close(void)
{
    /* Listener first: closing any socket re-listens a deferred ($40)
       listener on the freed bank, which would only be closed again. */
    if (spxn_private_have_listen) {
        spxn_private_rom_close(spxn_private_listen_fd);
        spxn_private_have_listen = 0;
    }
    if (spxn_private_state >= ST_CONNECTED) spxn_private_rom_close(spxn_private_conn_fd);
    spxn_private_poll_in = 0;
    spxn_private_state = ST_CLOSED;
}
