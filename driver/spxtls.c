/* Spectranext transparent TLS 1.2 client: port 443 by port, any other port
   through the SOCKET backend selector (DE = $FFF0). */

#include "spxtls.h"
#include "spxn_internal.h"

int16_t spxtls_connect_port(const char *hostname, uint16_t port) SPXN_CALLEE
{
    uint8_t ip4be[4];
    int16_t result;

    if (!hostname || hostname[0] == '\0' || port == 0u) return SPXN_EINVAL;

    /* Avoid changing the controller's DNS/SNI cache for an illegal state. */
    result = spxn_internal_require_closed();
    if (result != SPXN_OK) return result;

    result = spxn_resolve(hostname, ip4be);
    if (result != SPXN_OK) return result;

    /* 443 keeps the hardware-proven plain socket; the controller forces
       TLS on it. Other ports select the TLS backend explicitly. */
    return spxn_internal_connect_offload(
        ip4be, port, port == SPXTLS_PORT ? 0u : SPXN_SELECT_TLS);
}

int16_t spxtls_connect(const char *hostname) SPXN_FASTCALL
{
    return spxtls_connect_port(hostname, SPXTLS_PORT);
}
