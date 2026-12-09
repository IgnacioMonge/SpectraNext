/* Show the firmware build, controller readiness, Wi-Fi state and IPv4
   address. Run it first when a network program cannot connect. */
#include <stdio.h>
#include "spxinfo.h"
#include "spxn.h"
#include "spxwifi.h"

static struct spxn_status status;
static char version[SPXINFO_VERSION_SIZE];

int main(void)
{
    if (spxn_detect() != 1) {
        puts("Spectranext cartridge required");
        return 1;
    }
    if (spxinfo_version(version) == SPXN_OK)
        printf("Firmware   %s\n", version);
    if (spxn_status(&status) != SPXN_OK) {
        puts("Controller status unavailable");
        return 1;
    }
    printf("Controller %s\n",
           status.controller == SPXN_CONTROLLER_READY ? "ready" : "not ready");
    printf("Wi-Fi      %s\n",
           status.wifi == SPXWIFI_STATE_IP_OBTAINED ? "connected" : "not connected");

    /* Print the bytes in memory order. FuseX 1.10.1-fusex-0.3 stores
       127.0.0.1 as 7F 00 00 01, although the vendor calls it host order. */
    printf("IPv4       %u.%u.%u.%u\n", status.ip4host[0], status.ip4host[1],
           status.ip4host[2], status.ip4host[3]);
    return 0;
}
