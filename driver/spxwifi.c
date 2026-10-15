#include "spxwifi.h"
#include "spxn_rom.h"

#include <stddef.h>
#include <string.h>

typedef char spxwifi_ap_must_be_71_bytes[sizeof(struct spxwifi_ap) == 71u ? 1 : -1];
typedef char spxwifi_bssid_at_64[offsetof(struct spxwifi_ap, bssid) == 64u ? 1 : -1];
typedef char spxwifi_rssi_at_70[offsetof(struct spxwifi_ap, rssi) == 70u ? 1 : -1];
typedef char spxwifi_credentials_must_be_134_bytes[
    sizeof(struct spxwifi_credentials) == 134u ? 1 : -1
];

int16_t spxwifi_scan(void)
{
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;
    spxn_regs.a = 1u;
    if (spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY) return SPXN_EROM;
    return (int16_t)spxn_regs.a;
}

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

int16_t spxwifi_disconnect(void)
{
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;
    spxn_regs.a = 4u;
    if (spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY) return SPXN_EROM;
    return SPXN_OK;
}
