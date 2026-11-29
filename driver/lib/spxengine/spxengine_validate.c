#include "../../spxengine.h"
#include "../../spxengine_internal.h"
#include "../../spxn_rom.h"
#include <string.h>

static uint8_t string_fits(const char *text, uint16_t capacity)
{
    if (!text) return 0u;
#ifndef SPXN_HOST
    if ((uint16_t)(uintptr_t)text < 0x4000u) return 0u;
#endif
    if (text[0] == '\0') return 0u;

    while (capacity--) {
#ifndef SPXN_HOST
        if ((uint16_t)(uintptr_t)text < 0x4000u) return 0u;
#endif
        if (*text++ == '\0') return 1u;
    }
    return 0u;
}

int16_t spxengine_validate_input(const char *input, uint16_t capacity)
{
    return string_fits(input, capacity) ? SPXN_OK : SPXN_EINVAL;
}

int16_t spxengine_validate(const char *input, const char *output,
                           const char *operation)
{
    if (!input || !output || !operation) return SPXN_EINVAL;
#ifndef SPXN_HOST
    if ((uint16_t)(uintptr_t)input < 0x4000u ||
        (uint16_t)(uintptr_t)input == 0xFFFFu) return SPXN_EINVAL;
#endif
    if (input[0] == '\0' ||
        !string_fits(output, SPXENGINE_OUTPUT_CAPACITY) ||
        !string_fits(operation, SPXENGINE_OPERATION_CAPACITY))
        return SPXN_EINVAL;

    /* "N:path" names mount slot N; a path without a prefix uses the current
       slot (SETMOUNTPOINT), which rm requires: it refuses any ':'. */
    if (input[1] == ':') {
#ifndef SPXN_HOST
        if ((uint16_t)(uintptr_t)input == 0xFFFEu) return SPXN_EINVAL;
#endif
        if (input[0] < '0' || input[0] > '3' || input[2] == '\0')
            return SPXN_EINVAL;
    }

    /* The controller always creates output on RAM XFS, never on a selected
       mount. Reject an accidental N:path prefix instead of silently changing
       the caller's destination. */
    if (output[0] >= '0' && output[0] <= '9' && output[1] == ':')
        return SPXN_EINVAL;

    return SPXN_OK;
}
