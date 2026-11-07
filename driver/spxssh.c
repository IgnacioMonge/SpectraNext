/* Spectranext SSH client offload on any port. */

#include "spxssh.h"
#include "spxn_internal.h"

int16_t spxssh_connect(const char *user_at_host, uint16_t port) SPXN_CALLEE
{
    uint8_t ip4be[4];
    int16_t result;

    if (!user_at_host || user_at_host[0] == '\0' || port == 0u)
        return SPXN_EINVAL;

    result = spxn_internal_require_closed();
    if (result != SPXN_OK) return result;

    result = spxn_resolve(user_at_host, ip4be);
    if (result != SPXN_OK) return result;

    return spxn_internal_connect_offload(
        ip4be, port, port == SPXSSH_PORT ? 0u : SPXN_SELECT_SSH);
}
