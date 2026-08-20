/* Hardware/FuseX proof for controller identity operation 7. */

#include <stdint.h>
#include <stdio.h>

#include "spxinfo.h"
#include "spxn.h"

static struct spxinfo info;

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
    printf("PASS\n");
    return 0;
}
