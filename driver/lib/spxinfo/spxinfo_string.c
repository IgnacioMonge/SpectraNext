#include "../../spxinfo.h"
#include "../../spxn_rom.h"

int16_t spxinfo_string(uint8_t id, char *out, uint8_t capacity) SPXN_CALLEE
{
    if (!out || !capacity) return SPXN_EINVAL;
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;

    spxn_regs.a = 21u;
    spxn_regs.bc = (uint16_t)(((uint16_t)capacity << 8) | id);
    spxn_regs.hl = (uint16_t)(uintptr_t)out;
    if ((spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY) != 0u) {
        /* Older firmware leaves out untouched; 1.2 may leave a truncated copy. */
        out[0] = '\0';
        return SPXN_EROM;
    }
    out[capacity - 1u] = '\0';
    return SPXN_OK;
}
