/* Optional Spectranext controller message/version diagnostic surface. */

#ifndef SPXINFO_H
#define SPXINFO_H

#include <stdint.h>

#include "spxn.h"

#define SPXINFO_TEXT_SIZE 128u
#define SPXINFO_VERSION_SIZE 32u

struct spxinfo {
    uint8_t status;
    char text[SPXINFO_TEXT_SIZE];
};

/* Read operation 7's opaque text and result byte. Older controllers supplied
   an identity banner; firmware 1.1 supplies a queued message (possibly empty)
   and a pending flag in status. Reading may consume a message. The driver
   guarantees text[127] == '\0'. Use spxinfo_version() for firmware identity. */
int16_t spxinfo_read(struct spxinfo *out) SPXN_FASTCALL;

/* Read the firmware build version through SPECTRANEXT operation 15, such as
   "1.0-35711222". out holds SPXINFO_VERSION_SIZE bytes outside Page B and is
   NUL-terminated on success. Firmware older than 1.0 lacks the operation and
   reports carry; that returns SPXN_ENOTSUP with out[0] == '\0'. */
int16_t spxinfo_version(char *out) SPXN_FASTCALL;

#endif
