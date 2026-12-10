#ifndef SPXINFO_MEMBERS_H
#define SPXINFO_MEMBERS_H
#include "../../spxinfo.h"
#include "../../spxn_rom.h"

/* Caller has detected the cartridge and validated the destination. */
int16_t spxinfo_version_present(char *out) SPXN_FASTCALL;
uint8_t spxinfo_reviewed_2x(const char *version) SPXN_FASTCALL;
int16_t spxinfo_engine_command(void);
#endif
