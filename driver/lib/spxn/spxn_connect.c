#include "spxn_members.h"

int16_t spxn_connect(const uint8_t *ip4be, uint16_t port) SPXN_CALLEE
{
    if (spxn_private_state != ST_CLOSED) return SPXN_EBADSTATE;
    if (spxn_detect() != 1) return SPXN_ENOTSUP;
    /* Destination 22 is the cart's SSH offload and 443 its TLS client;
       neither is the raw byte stream this call promises. */
    if (port == 22u || port == 443u) return SPXN_EPORT;

    return spxn_private_connect_stream(ip4be, port, 0u);
}
