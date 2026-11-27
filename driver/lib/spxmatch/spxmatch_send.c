#include "spxmatch_members.h"

int16_t spxmatch_send(uint8_t socket, uint8_t command, uint8_t action,
                      const char *text) SPXN_CALLEE
{
    return spxmatch_private_match_request(socket, command, action, text, 0u, 0u);
}
