#include "spxengine_async.h"
#include "spxengine_internal.h"
#include "spxn_rom.h"

/* A strong definition also exported by SPXMATCH_CHANNEL1: two independent
   channel-1 owners must fail to link, even if their commands finish early. */
uint8_t spxn_channel1_owner = 1u;

static uint8_t pending;
static int16_t completed = SPXN_EBADSTATE;
static int16_t minus_three;

/* send: 0 accepted, negative local error. poll: 0 pending, 1 done,
   0x100|raw for a controller failure. Both preserve pages and caller IFF. */
extern int16_t spxengine_async_rom(uint8_t submit) SPXN_FASTCALL;
extern int16_t spxengine_async_detect(void);
extern void spxn_rom_error_set(uint8_t error) SPXN_FASTCALL;

int16_t spxengine_async(const char *input, const char *output,
                        const char *operation) SPXN_CALLEE
{
    int16_t result = spxengine_validate(input, output, operation);

    if (result != SPXN_OK) return result;
    if (pending) return SPXN_EBADSTATE;
    if (spxengine_async_detect() != 1) return SPXN_ENOTSUP;

    spxn_regs.hl = (uint16_t)(uintptr_t)input;
    spxn_regs.de = (uint16_t)(uintptr_t)output;
    spxn_regs.bc = (uint16_t)(uintptr_t)operation;
    result = spxengine_async_rom(1u);
    if (result == SPXN_OK) {
        minus_three = spxengine_error(0xFDu, operation);
        pending = 1u;
    }
    return result;
}

int16_t spxengine_result(void)
{
    int16_t result;
    uint8_t raw;

    if (!pending) return completed;
    result = spxengine_async_rom(0u);
    if (result == SPXENGINE_PENDING) return result;
    /* A mapping/capability error cannot prove the hardware finished. */
    if (result < 0) return result;
    if (result == SPXENGINE_DONE) completed = result;
    else {
        raw = (uint8_t)result;
        spxn_rom_error_set(raw);
        completed = raw == 0xFDu ? minus_three : spxengine_error(raw, 0);
    }
    pending = 0u;
    return completed;
}
