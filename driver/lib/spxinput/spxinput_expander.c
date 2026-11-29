#include "../../spxinput.h"
#include "../../spxinfo.h"
#include "../../spxn_rom.h"

int16_t spxinput_expander(uint8_t action, struct spxinput_expander *out) SPXN_CALLEE
{
    if (!out || action > SPXINPUT_EXPANDER_START) return SPXN_EINVAL;
    if (!spxinfo_has_beta2()) return SPXN_ENOTSUP;
    out->state = action;
    spxn_regs.a = 23u;
    spxn_regs.hl = (uint16_t)(uintptr_t)out;
    return spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY ? SPXN_EROM : SPXN_OK;
}
