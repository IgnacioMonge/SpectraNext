#ifndef SPXWIFI_MEMBERS_H
#define SPXWIFI_MEMBERS_H

#include "../../spxwifi.h"
#include "../../spxn_rom.h"

#include <stddef.h>
#include <string.h>

typedef char spxwifi_ap_must_be_71_bytes[sizeof(struct spxwifi_ap) == 71u ? 1 : -1];
typedef char spxwifi_bssid_at_64[offsetof(struct spxwifi_ap, bssid) == 64u ? 1 : -1];
typedef char spxwifi_rssi_at_70[offsetof(struct spxwifi_ap, rssi) == 70u ? 1 : -1];
typedef char spxwifi_credentials_must_be_134_bytes[
    sizeof(struct spxwifi_credentials) == 134u ? 1 : -1
];

#endif
