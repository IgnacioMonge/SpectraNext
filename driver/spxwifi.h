/* Optional foreground Wi-Fi management through SPECTRANEXT operations 1..4. */

#ifndef SPXWIFI_H
#define SPXWIFI_H

#include <stdint.h>
#include "spxn.h"

#define SPXWIFI_SSID_SIZE     64u
#define SPXWIFI_PASSWORD_SIZE 64u
#define SPXWIFI_BSSID_SIZE     6u

#define SPXWIFI_STATE_DISCONNECTED 0u
#define SPXWIFI_STATE_CONNECTING   1u
#define SPXWIFI_STATE_ASSOCIATED   2u
#define SPXWIFI_STATE_IP_OBTAINED  3u

/* Exact 71-byte ROM result. RSSI is signed dBm; zero RSSI and all-zero BSSID
   mean unavailable metadata. Older ROMs only write the 64-byte SSID field. */
struct spxwifi_ap {
    char ssid[SPXWIFI_SSID_SIZE];
    uint8_t bssid[SPXWIFI_BSSID_SIZE];
    int8_t rssi;
};

/* Caller-owned, fixed-width storage: the ROM reads all 64 bytes of each text
   field, even after NUL. Zero-initialize the whole object, then fill it. SSID
   must be nonempty; both text fields must contain a NUL. Empty password permits
   an open AP. All-zero BSSID means no preference. A nonzero BSSID is a hint
   that legacy firmware ignores; this API does not guarantee BSSID pinning. */
struct spxwifi_credentials {
    char ssid[SPXWIFI_SSID_SIZE];
    char password[SPXWIFI_PASSWORD_SIZE];
    uint8_t bssid[SPXWIFI_BSSID_SIZE];
};

/* Scan synchronously: returns 0..255 networks, or a negative SPXN_* error.
   Firmware owns the result list until the next scan. One network is success. */
int16_t spxwifi_scan(void);

/* Read index from the latest scan. No cached count or driver-owned list.
   out is cleared before the ROM call and on errors; success forces ssid[63]
   to NUL. Legacy SSID-only results therefore have zero BSSID/RSSI. */
int16_t spxwifi_get_ap(uint8_t index, struct spxwifi_ap *out) SPXN_CALLEE;

/* Submit a join request. SPXN_OK is not association/DHCP success: inspect
   spxn_status().wifi and ip4host afterwards with a caller-owned wait budget.
   No sockets are opened/closed and credentials are neither copied into driver
   storage nor logged. Firmware owns any credential persistence policy. */
int16_t spxwifi_connect(const struct spxwifi_credentials *credentials) SPXN_FASTCALL;

/* Request disconnection. Caller must close its sockets first. No automatic
   reconnect or rollback to a previous AP; firmware owns disconnect timing. */
int16_t spxwifi_disconnect(void);

/* All objects must remain in Spectrum RAM ($4000+) for the full call. Calls
   can block inside ROM; no ISR/NMI use. Minimum firmware is unchanged. */

#endif
