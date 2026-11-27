#include "spxwifi_members.h"

int16_t spxwifi_connect(const struct spxwifi_credentials *credentials) SPXN_FASTCALL
{
    uint8_t i;
    uint8_t has_bssid = 0u;

    if (!credentials || credentials->ssid[0] == '\0' ||
        !memchr(credentials->ssid, '\0', SPXWIFI_SSID_SIZE) ||
        !memchr(credentials->password, '\0', SPXWIFI_PASSWORD_SIZE))
        return SPXN_EINVAL;
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;

    for (i = 0u; i < SPXWIFI_BSSID_SIZE; ++i)
        has_bssid |= credentials->bssid[i];
    spxn_regs.a = 3u;
    spxn_regs.hl = (uint16_t)(uintptr_t)credentials->ssid;
    spxn_regs.de = (uint16_t)(uintptr_t)credentials->password;
    spxn_regs.bc = has_bssid ? (uint16_t)(uintptr_t)credentials->bssid : 0u;
    if (spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY) return SPXN_EROM;
    return SPXN_OK;
}
