#include "spxengine_async_members.h"

int16_t spxengine_result_on(uint8_t channel) SPXN_FASTCALL
{
    int16_t result;
    uint8_t raw;

    if (channel > 1u) return SPXN_EINVAL;
    if (!spxengine_async_private_pending[channel]) return spxengine_async_private_completed[channel];
    result = spxengine_async_rom(channel ? 0u : 2u);
    if (result == SPXENGINE_PENDING) return result;
    /* A mapping/capability error cannot prove the hardware finished. */
    if (result < 0) return result;
    if (result == SPXENGINE_DONE) spxengine_async_private_completed[channel] = result;
    else {
        raw = (uint8_t)result;
        spxn_rom_error_set(raw);
        spxengine_async_private_completed[channel] = raw == 0xFDu ? spxengine_async_private_minus_three[channel] : spxengine_error(raw, 0);
    }
    spxengine_async_private_pending[channel] = 0u;
    return spxengine_async_private_completed[channel];
}
