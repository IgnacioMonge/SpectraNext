#include "../../spxengine.h"
#include "../../spxengine_internal.h"
#include "../../spxn_rom.h"
#include <string.h>

static uint8_t string_fits(const char *text, uint16_t capacity)
{
    if (!text || text[0] == '\0') return 0u;

    while (capacity--) {
        if (*text++ == '\0') return 1u;
    }
    return 0u;
}

int16_t spxengine_validate(const char *input, const char *output,
                           const char *operation)
{
    if (!string_fits(input, SPXENGINE_INPUT_CAPACITY) ||
        !string_fits(output, SPXENGINE_OUTPUT_CAPACITY) ||
        !string_fits(operation, SPXENGINE_OPERATION_CAPACITY))
        return SPXN_EINVAL;

    /* "N:path" names mount slot N; a path without a prefix uses the current
       slot (SETMOUNTPOINT), which rm requires: it refuses any ':'. */
    if (input[1] == ':' &&
        (input[0] < '0' || input[0] > '3' || input[2] == '\0'))
        return SPXN_EINVAL;

    /* The controller always creates output on RAM XFS, never on a selected
       mount. Reject an accidental N:path prefix instead of silently changing
       the caller's destination. */
    if (output[0] >= '0' && output[0] <= '9' && output[1] == ':')
        return SPXN_EINVAL;

    return SPXN_OK;
}
