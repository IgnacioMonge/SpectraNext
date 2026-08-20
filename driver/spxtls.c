/* Spectranext transparent TLS 1.2 client on destination port 443. */

#include "spxtls.h"
#include "spxn_internal.h"

int16_t spxtls_connect(const char *hostname) SPXN_FASTCALL
{
    uint8_t ip4be[4];
    int16_t result;

    if (!hostname || hostname[0] == '\0') return SPXN_EINVAL;

    /* Avoid changing the controller's DNS/SNI cache for an illegal state. */
    result = spxn_internal_require_closed();
    if (result != SPXN_OK) return result;

    result = spxn_resolve(hostname, ip4be);
    if (result != SPXN_OK) return result;

    return spxn_internal_connect_tls_ip(ip4be);
}
