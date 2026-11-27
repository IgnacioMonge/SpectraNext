#include "spxwifi_members.h"

int16_t spxwifi_get_ap(uint8_t index, struct spxwifi_ap *out) SPXN_CALLEE
{
    if (!out) return SPXN_EINVAL;
    memset(out, 0, sizeof *out);
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;

    spxn_regs.a = 2u;
    spxn_regs.bc = index;
    spxn_regs.de = (uint16_t)(uintptr_t)out;
    if (spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY) {
        memset(out, 0, sizeof *out);
        return SPXN_EROM;
    }
    out->ssid[SPXWIFI_SSID_SIZE - 1u] = '\0';
    return SPXN_OK;
}
