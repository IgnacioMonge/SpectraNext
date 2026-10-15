/* Standalone link/footprint gate: Wi-Fi must not pull TCP, VFS or version API. */
#include "../spxwifi.h"
#include "../spxn_rom.h"

/* Keep the same caller-owned objects in the candidate and baseline. */
struct spxwifi_ap wifi_check_ap;
const struct spxwifi_credentials wifi_check_credentials = {"test-ap", "", {0}};

int main(void)
{
    int16_t result = spxn_rom_error();
#ifndef SPXWIFI_BASELINE
    result += spxwifi_scan();
    result += spxwifi_get_ap(0u, &wifi_check_ap);
    result += spxwifi_connect(&wifi_check_credentials);
    result += spxwifi_disconnect();
#endif
    return result;
}
