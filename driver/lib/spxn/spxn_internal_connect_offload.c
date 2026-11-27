#include "spxn_members.h"

int16_t spxn_internal_connect_offload(const uint8_t *ip4be, uint16_t port,
                                      uint16_t selector) SPXN_CALLEE
{
    if (spxn_private_state != ST_CLOSED) return SPXN_EBADSTATE;

    /* The caller has just resolved the hostname: the controller takes the
       TLS SNI name / SSH user and host from its DNS cache by address. */
    return spxn_private_connect_stream(ip4be, port, selector);
}
