#include "spxengine_async_members.h"

int16_t spxengine_async(const char *input, const char *output,
                        const char *operation) SPXN_CALLEE
{
    int16_t result = spxengine_validate(input, output, operation);

    if (result != SPXN_OK) return result;
    if (spxengine_async_private_pending) return SPXN_EBADSTATE;
    if (spxengine_async_detect() != 1) return SPXN_ENOTSUP;

    spxn_regs.hl = (uint16_t)(uintptr_t)input;
    spxn_regs.de = (uint16_t)(uintptr_t)output;
    spxn_regs.bc = (uint16_t)(uintptr_t)operation;
    result = spxengine_async_rom(1u);
    if (result == SPXN_OK) {
        spxengine_async_private_minus_three = spxengine_error(0xFDu, operation);
        spxengine_async_private_pending = 1u;
    }
    return result;
}
