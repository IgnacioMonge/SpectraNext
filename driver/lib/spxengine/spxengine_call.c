#include "../../spxengine.h"
#include "../../spxengine_internal.h"
#include "../../spxn_rom.h"
#include <string.h>

int16_t spxengine_call(const char *input, const char *output,
                       const char *operation) SPXN_CALLEE
{
    uint8_t flags;
    int16_t command;
    int16_t result = spxengine_validate(input, output, operation);

    if (result != SPXN_OK) return result;

    command = spxinfo_engine_command();
    if (command < 0) return command;
    result = spxengine_validate_input(input, command == 22u ?
        SPXENGINE_INPUT_CAPACITY : SPXENGINE_LEGACY_INPUT_CAPACITY);
    if (result != SPXN_OK) return result;

    spxn_regs.a = (uint8_t)command;
    spxn_regs.hl = (uint16_t)(uintptr_t)input;
    spxn_regs.de = (uint16_t)(uintptr_t)output;
    spxn_regs.bc = (uint16_t)(uintptr_t)operation;
    flags = spxn_rom_ixcall(ROM_SPECTRANEXT);
    if ((flags & ROM_CARRY) != 0u) return spxengine_error(spxn_regs.a, operation);
    return SPXN_OK;
}
