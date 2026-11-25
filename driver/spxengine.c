/* Spectranext controller engine calls through SPECTRANEXT operation 6. */

#include "spxengine.h"
#include "spxengine_internal.h"
#include "spxn_rom.h"
#include <string.h>

static uint8_t string_fits(const char *text, uint16_t capacity)
{
    if (!text || text[0] == '\0') return 0u;

    while (capacity--) {
        if (*text++ == '\0') return 1u;
    }
    return 0u;
}

/* The controller interprets -3 per engine. Decode just argv[0], on the
   error path, including quoted fragments and the ASCII space separator. */
static int16_t engine_error_minus_three(const char *operation)
{
    char name[4];  /* cp, rm, lz4, zip */
    char quote = 0;
    uint8_t n = 0;

    while (*operation == ' ') ++operation;
    while (*operation) {
        char c = *operation++;
        if (quote && c == quote) {
            quote = 0;
        } else if (!quote && (c == '\'' || c == '"')) {
            quote = c;
        } else {
            if (!quote && c == ' ') break;
            if (n == sizeof name - 1u) return SPXENGINE_EJSON;
            name[n++] = c;
        }
    }
    name[n] = '\0';
    if (strcmp(name, "zip") == 0) return SPXENGINE_EARCHIVE;
    if (strcmp(name, "cp") == 0 || strcmp(name, "rm") == 0 ||
        strcmp(name, "lz4") == 0) return SPXENGINE_EARGV;
    return SPXENGINE_EJSON;
}

int16_t spxengine_error(uint8_t raw, const char *operation)
{
    switch (raw) {
    case 0xFFu: return SPXENGINE_EENGINE;    /* -1 */
    case 0xFEu: return SPXENGINE_EIO;        /* -2 */
    case 0xFDu: return engine_error_minus_three(operation);
    case 0xFCu: return SPXENGINE_EJSONPATH;  /* -4 */
    case 0xFBu: return SPXENGINE_ENONSCALAR; /* -5 */
    case 0xFAu: return SPXENGINE_EARGV;      /* -6 */
    case 0xF8u: return SPXENGINE_ERATELIMIT; /* -8, HTTP 429 */
    default:    return SPXENGINE_EREMOTE;
    }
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

int16_t spxengine_call(const char *input, const char *output,
                       const char *operation) SPXN_CALLEE
{
    uint8_t flags;
    int16_t result = spxengine_validate(input, output, operation);

    if (result != SPXN_OK) return result;

    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;

    spxn_regs.a = 6u;
    spxn_regs.hl = (uint16_t)(uintptr_t)input;
    spxn_regs.de = (uint16_t)(uintptr_t)output;
    spxn_regs.bc = (uint16_t)(uintptr_t)operation;
    flags = spxn_rom_ixcall(ROM_SPECTRANEXT);
    if ((flags & ROM_CARRY) != 0u) return spxengine_error(spxn_regs.a, operation);
    return SPXN_OK;
}
