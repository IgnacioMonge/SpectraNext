#include "spxn_members.h"

int16_t spxn_internal_stream_fd(void)
{
    return spxn_private_state >= ST_CONNECTED ? (int16_t)spxn_private_conn_fd : SPXN_EBADSTATE;
}
