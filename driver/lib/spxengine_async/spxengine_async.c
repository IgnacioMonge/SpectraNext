#include "spxengine_async_members.h"

int16_t spxengine_async(const char *input, const char *output,
                        const char *operation) SPXN_CALLEE
{
    return spxengine_async_on(1u, input, output, operation);
}
