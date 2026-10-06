/* Hardware/FuseX proof for controller identity operations 7 and 15. */

#include <stdint.h>
#include <stdio.h>

#include "spxinfo.h"
#include "spxn.h"

static struct spxinfo info;
static char version[SPXINFO_VERSION_SIZE];

int main(void)
{
    int16_t result;

    printf("SPXINFO PROOF\n");
    result = spxinfo_read(&info);
    if (result == SPXN_ENOTSUP) {
        printf("FAIL DETECT\n");
        return 1;
    }
    if (result != SPXN_OK) {
        printf("FAIL INFO %d ROM %u\n", result,
               (unsigned)spxn_rom_error());
        return 1;
    }
    printf("OK DETECT\n");
    printf("OK INFO\n");
    if (info.text[0] == '\0') {
        printf("FAIL EMPTY INFO\n");
        return 1;
    }

    printf("STATUS %u\n", (unsigned)info.status);
    printf("%s\n", info.text);
    result = spxinfo_version(version);
    if (result == SPXN_OK)
        printf("VERSION %s\n", version);
    else if (result == SPXN_ENOTSUP)
        printf("VERSION UNAVAILABLE (FIRMWARE BEFORE 1.0)\n");
    else {
        printf("FAIL VERSION %d\n", result);
        return 1;
    }
    printf("PASS\n");
    return 0;
}
