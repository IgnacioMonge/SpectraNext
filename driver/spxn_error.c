/* Shared ROM diagnostic state for socket and VFS jump-table calls. */

#include "spxn.h"
#include "spxn_rom.h"

static uint8_t last_error;

uint8_t spxn_rom_error(void)
{
    return last_error;
}

uint8_t spxn_rom_failed(uint8_t flags)
{
    if (flags & ROM_CARRY) {
        last_error = spxn_regs.a;
        return 1;
    }
    return 0;
}
