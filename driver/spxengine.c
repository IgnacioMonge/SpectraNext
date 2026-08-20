/* Spectranext controller engine calls through SPECTRANEXT operation 6. */

#include "spxengine.h"
#include "spxn_rom.h"

static uint8_t string_fits(const char *text, uint16_t capacity)
{
    if (!text || text[0] == '\0') return 0u;

    while (capacity--) {
        if (*text++ == '\0') return 1u;
    }
    return 0u;
}

static int16_t translate_error(uint8_t raw)
{
    switch (raw) {
    case 0xFFu: return SPXENGINE_EENGINE;    /* -1 */
    case 0xFEu: return SPXENGINE_EIO;        /* -2 */
    case 0xFDu: return SPXENGINE_EJSON;      /* -3 */
    case 0xFCu: return SPXENGINE_EJSONPATH;  /* -4 */
    case 0xFBu: return SPXENGINE_ENONSCALAR; /* -5 */
    case 0xFAu: return SPXENGINE_EARGV;      /* -6 */
    default:    return SPXENGINE_EREMOTE;
    }
}

int16_t spxengine_call(const char *input, const char *output,
                       const char *operation) SPXN_CALLEE
{
    uint8_t flags;

    if (!string_fits(input, SPXENGINE_INPUT_CAPACITY) ||
        !string_fits(output, SPXENGINE_OUTPUT_CAPACITY) ||
        !string_fits(operation, SPXENGINE_OPERATION_CAPACITY))
        return SPXN_EINVAL;

    if (input[0] < '0' || input[0] > '3' || input[1] != ':' ||
        input[2] == '\0')
        return SPXN_EINVAL;

    /* The controller always creates output on RAM XFS, never on a selected
       mount. Reject an accidental N:path prefix instead of silently changing
       the caller's destination. */
    if (output[0] >= '0' && output[0] <= '9' && output[1] == ':')
        return SPXN_EINVAL;

    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;

    spxn_regs.a = 6u;
    spxn_regs.hl = (uint16_t)(uintptr_t)input;
    spxn_regs.de = (uint16_t)(uintptr_t)output;
    spxn_regs.bc = (uint16_t)(uintptr_t)operation;
    flags = spxn_rom_ixcall(ROM_SPECTRANEXT);
    if ((flags & ROM_CARRY) != 0u) return translate_error(spxn_regs.a);
    return SPXN_OK;
}
