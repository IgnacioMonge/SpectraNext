#include "spxf_members.h"

SPXF_PRIVATE uint8_t spxf_private_path_bad(const char *path, uint8_t limit)
{
    uint8_t n = 0;
    uint8_t prefix;

    if (!path || !path[0]) return SPXF_PATH_INVALID;
    prefix = (uint8_t)(path[0] >= '0' && path[0] <= '3' && path[1] == ':' ? 2u : 0u);
    while (path[n]) {
        if (n == 255u) return SPXF_PATH_INVALID; /* Dispatcher scans the original string. */
        ++n;
    }
    if (n == prefix || path[n - 1u] == ' ') return SPXF_PATH_INVALID;
    return n - prefix > limit ? SPXF_PATH_LONG : 0u;
}
