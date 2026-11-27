#include "spxengine_async_members.h"

int16_t spxengine_result(void)
{
    int16_t result;
    uint8_t raw;

    if (!spxengine_async_private_pending) return spxengine_async_private_completed;
    result = spxengine_async_rom(0u);
    if (result == SPXENGINE_PENDING) return result;
    /* A mapping/capability error cannot prove the hardware finished. */
    if (result < 0) return result;
    if (result == SPXENGINE_DONE) spxengine_async_private_completed = result;
    else {
        raw = (uint8_t)result;
        spxn_rom_error_set(raw);
        spxengine_async_private_completed = raw == 0xFDu ? spxengine_async_private_minus_three : spxengine_error(raw, 0);
    }
    spxengine_async_private_pending = 0u;
    return spxengine_async_private_completed;
}
