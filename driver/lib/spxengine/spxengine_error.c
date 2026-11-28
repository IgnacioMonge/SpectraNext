#include "../../spxengine.h"
#include "../../spxengine_internal.h"
#include "../../spxn_rom.h"
#include <string.h>

/* The controller interprets -3 per engine. Decode just argv[0], on the
   error path, including quoted fragments and the ASCII space separator. */
static int16_t engine_error_minus_three(const char *operation)
{
    char name[6];  /* cp, rm, lz4, zip, image */
    char quote = 0;
    uint8_t n = 0;

    while (*operation == ' ') ++operation;
    while (*operation) {
        char c = *operation++;
        if (quote && c == quote) {
            quote = 0;
        } else if (!quote && (c == '\'' || c == '"')) {
            quote = c;
        } else {
            if (!quote && c == ' ') break;
            if (n == sizeof name - 1u) return SPXENGINE_EJSON;
            name[n++] = c;
        }
    }
    name[n] = '\0';
    if (strcmp(name, "zip") == 0) return SPXENGINE_EARCHIVE;
    if (strcmp(name, "cp") == 0 || strcmp(name, "rm") == 0 ||
        strcmp(name, "lz4") == 0 || strcmp(name, "image") == 0)
        return SPXENGINE_EARGV;
    return SPXENGINE_EJSON;
}

int16_t spxengine_error(uint8_t raw, const char *operation)
{
    switch (raw) {
    case 0xFFu: return SPXENGINE_EENGINE;    /* -1 */
    case 0xFEu: return SPXENGINE_EIO;        /* -2 */
    case 0xFDu: return engine_error_minus_three(operation);
    case 0xFCu: return SPXENGINE_EJSONPATH;  /* -4 */
    case 0xFBu: return SPXENGINE_ENONSCALAR; /* -5 */
    case 0xFAu: return SPXENGINE_EARGV;      /* -6 */
    case 0xF8u: return SPXENGINE_ERATELIMIT; /* -8, HTTP 429 */
    default:    return SPXENGINE_EREMOTE;
    }
}
