#include "spxf_members.h"

int16_t spxf_open(const char *path, uint16_t flags, uint16_t mode) SPXN_CALLEE
{
    return spxf_private_open_words(path, flags, mode);
}
