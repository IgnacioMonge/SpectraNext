#include "spxf_members.h"

uint8_t spxf_open_count(void)
{
    return spxf_private_open_count;
}
