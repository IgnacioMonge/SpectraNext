#include "spxvault_members.h"

SPXVAULT_PRIVATE uint8_t spxvault_private_range(const void *buffer, uint16_t length)
{
    if (!buffer) return 0;
#ifndef SPXN_HOST
    if ((uint16_t)(uintptr_t)buffer < 0x4000u ||
        (length && (uint16_t)(uintptr_t)buffer > (uint16_t)(0u - length))) return 0;
#else
    (void)length;
#endif
    return 1;
}

SPXVAULT_PRIVATE uint8_t spxvault_private_string(const char *text, uint8_t maximum)
{
    uint8_t length;
    if (!text) return 0;
#ifndef SPXN_HOST
    if ((uint16_t)(uintptr_t)text < 0x4000u) return 0;
#endif
    for (length = 0; length <= maximum; ++length) {
        uint8_t value = (uint8_t)*text;
        if (!value) return length != 0;
        if (value < 32u || value > 126u) return 0;
#ifndef SPXN_HOST
        if ((uint16_t)(uintptr_t)text == 0xFFFFu) return 0;
#endif
        ++text;
    }
    return 0;
}
