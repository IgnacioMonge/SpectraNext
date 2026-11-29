#include "../../spxinput.h"
#include "../../spxn_rom.h"

int16_t spxinput_gamepad(struct spxinput_gamepad *out) SPXN_FASTCALL
{
    if (!out) return SPXN_EINVAL;
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;
    spxn_regs.a = 14u;
    spxn_regs.hl = (uint16_t)(uintptr_t)out;
    return spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY ? SPXN_EROM : SPXN_OK;
}
