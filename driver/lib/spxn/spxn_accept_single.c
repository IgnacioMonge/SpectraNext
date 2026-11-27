#include "spxn_members.h"

/* One-client service: the listening bank is already the TCP stream after
   POLLCON. Transfer its ownership without ROM ACCEPT opening a second listener.
   The ordinary spxn_accept() policy remains available and unchanged. */
int16_t spxn_accept_single(void)
{
    int16_t flags;

    if (spxn_private_state != ST_LISTENING) return SPXN_EBADSTATE;
    flags = spxn_poll();
    if (flags < 0) return flags;
    if ((flags & (SPXN_POLLCON | SPXN_POLLNVAL)) != SPXN_POLLCON)
        return SPXN_EBADSTATE;

    spxn_private_conn_fd = spxn_private_listen_fd;
    spxn_private_have_listen = 0;
    spxn_private_state = ST_SINGLE;
    return SPXN_OK;
}
