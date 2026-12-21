#include "spxinfo_members.h"
#include <string.h>

/* Operation 15 identities checked against the OTA images in docs/sources.md. */
uint8_t spxinfo_reviewed_2x(const char *version) SPXN_FASTCALL
{
    return !strcmp(version, "2.0-79607872") || !strcmp(version, "2.0-cba36a12") ||
           !strcmp(version, "2.1-9ba5a90d") || !strcmp(version, "2.1-981cb29b") ||
           !strcmp(version, "2.1-d4450169");
}
