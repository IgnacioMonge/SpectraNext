#include "spxn_members.h"

/* spxmatch opens the socket in its overlay; only the adoption is resident.
   poll_in is already 0 in CLOSED. */
void spxn_internal_adopt_stream(uint8_t fd) SPXN_FASTCALL
{
    spxn_private_conn_fd = fd;
    spxn_private_state = ST_CONNECTED;
}
