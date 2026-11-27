#include "spxf_members.h"

int16_t spxf_open_raw(const char *path, uint16_t de) SPXN_CALLEE
{
    return spxf_private_open_words(path, de, 0);
}
