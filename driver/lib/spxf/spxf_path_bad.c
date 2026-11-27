#include "spxf_members.h"

SPXF_PRIVATE uint8_t spxf_private_path_bad(const char *path)
{
    uint8_t n = 0;

    if (!path || !path[0]) return 1u;
    while (path[n]) {
        if (n == 255u) return 1u;
        ++n;
    }
    return (uint8_t)(path[n - 1u] == ' ');
}
