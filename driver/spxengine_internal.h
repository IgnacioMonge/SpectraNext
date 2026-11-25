#ifndef SPXENGINE_INTERNAL_H
#define SPXENGINE_INTERNAL_H

#include "spxengine.h"

int16_t spxengine_validate(const char *input, const char *output,
                           const char *operation);
int16_t spxengine_error(uint8_t raw, const char *operation);

#endif
