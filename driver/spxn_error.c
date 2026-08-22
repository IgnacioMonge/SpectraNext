/* Shared ROM diagnostic state for socket and VFS jump-table calls. */

#include "spxn.h"
#include "spxn_rom.h"

static uint8_t last_error;

uint8_t spxn_rom_error(void)
{
    return last_error;
}

void spxn_rom_error_set(uint8_t error)
{
    last_error = error;
}
