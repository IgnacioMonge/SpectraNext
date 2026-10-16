/* Hardware/FuseX proof for controller message/version/string operations 7,
   15 and 21. */

#include <stdint.h>
#include <stdio.h>

#include "spxinfo.h"
#include "spxn.h"

static struct spxinfo info;
static char version[SPXINFO_VERSION_SIZE];
static char string[SPXINFO_STRING_SIZE];

extern void con_putc(uint8_t c) SPXN_FASTCALL;

/* Firmware 1.2 and later must serve the local strings of operation 21. */
static uint8_t has_strings(const char *build)
{
    uint8_t major = 0u;
    uint8_t minor = 0u;

    while (*build >= '0' && *build <= '9')
        major = (uint8_t)(major * 10u + (uint8_t)(*build++ - '0'));
    if (*build++ != '.') return 0u;
    while (*build >= '0' && *build <= '9')
        minor = (uint8_t)(minor * 10u + (uint8_t)(*build++ - '0'));
    return (uint8_t)(major > 1u || (major == 1u && minor >= 2u));
}

static void say(const char *text)
{
    printf("%s\n", text);
    while (*text) con_putc((uint8_t)*text++);
    con_putc('\n');
}

int main(void)
{
    int16_t result;
    uint8_t id;
    char line[80];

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
    /* Peer IDs stay unavailable without an established match. */
    for (id = SPXINFO_STRING_SERIAL; id <= SPXINFO_STRING_MATCH_INITIATOR; ++id) {
        if (spxinfo_string(id, string, sizeof string) == SPXN_OK)
            sprintf(line, "STRING %u %s", (unsigned)id, string);
        else if (id <= SPXINFO_STRING_MATCH_NAME && has_strings(version)) {
            sprintf(line, "FAIL STRING %u ROM %u", (unsigned)id,
                    (unsigned)spxn_rom_error());
            say(line);
            return 1;
        }
        else
            sprintf(line, "STRING %u UNAVAILABLE", (unsigned)id);
        say(line);
    }
    say("PASS");
    return 0;
}
