#include "spxinfo_members.h"

#ifndef SPXINFO_STRING_ONLY
uint8_t spxinfo_has_beta2(void)
{
    return spxinfo_engine_command() == 22;
}
#endif
