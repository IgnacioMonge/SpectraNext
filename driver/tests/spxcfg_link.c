/* Link every typed call while keeping the build fixture inert on startup. */
#include "../spxcfg.h"

static char buffer[SPXCFG_STRING_SIZE];
static volatile uint8_t exercise;
int main(void)
{
    int16_t result;
    if (!exercise) return 0;
    result = spxcfg_copy();
    if (result == SPXN_OK) result = spxcfg_find_section(0x1234u);
    if (result == SPXN_OK) result = spxcfg_create_section(0x1234u);
    if (result == SPXN_OK) result = spxcfg_get_string(0u, buffer, sizeof buffer);
    if (result == SPXN_OK) result = spxcfg_set_string(0u, "value");
    return result == SPXN_OK ? spxcfg_commit() : spxcfg_abandon();
}
