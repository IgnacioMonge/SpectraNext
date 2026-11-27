#include "spxn_members.h"

/* The latest successful POLLIN poll grants one recv; every later poll revokes it. */
SPXN_PRIVATE uint8_t spxn_private_poll_in;
