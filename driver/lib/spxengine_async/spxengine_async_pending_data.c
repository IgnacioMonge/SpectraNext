#include "spxengine_async_members.h"

/* One channel-1 owner, pulled with either asynchronous entry point. */
uint8_t spxn_channel1_owner = 1u;
SPXENGINE_ASYNC_PRIVATE uint8_t spxengine_async_private_pending[2];
