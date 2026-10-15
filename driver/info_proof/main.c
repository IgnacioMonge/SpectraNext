/* Hardware/FuseX proof for controller message/version operations 7 and 15. */

#include <stdint.h>
#include <stdio.h>

#include "spxinfo.h"
#include "spxn.h"

static struct spxinfo info;
static char version[SPXINFO_VERSION_SIZE];

extern void con_putc(uint8_t c) __z88dk_fastcall;

static void say(const char *text)
{
    printf("%s\n", text);
    while (*text) con_putc((uint8_t)*text++);
    con_putc('\n');
}

int main(void)
{
    int16_t result;
    char line[48];

    say("SPXINFO PROOF");
    result = spxinfo_read(&info);
    if (result == SPXN_ENOTSUP) {
        say("FAIL DETECT");
        return 1;
    }
    if (result != SPXN_OK) {
        sprintf(line, "FAIL INFO %d ROM %u", result,
                (unsigned)spxn_rom_error());
        say(line);
        return 1;
    }
    say("OK DETECT");
    say("OK INFO");
    sprintf(line, "STATUS %u", (unsigned)info.status);
    say(line);
    if (info.text[0]) say(info.text);
    else say("NO MESSAGE");
    result = spxinfo_version(version);
    if (result == SPXN_OK) {
        sprintf(line, "VERSION %s", version);
        say(line);
    }
    else if (result == SPXN_ENOTSUP)
        say("VERSION UNAVAILABLE (FIRMWARE BEFORE 1.0)");
    else {
        sprintf(line, "FAIL VERSION %d", result);
        say(line);
        return 1;
    }
    say("PASS");
    return 0;
}
