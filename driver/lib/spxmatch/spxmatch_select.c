#include "spxmatch_members.h"

int16_t spxmatch_select(uint8_t socket, uint8_t command, uint8_t index,
                        uint16_t revision, const char *code) SPXN_CALLEE
{
    if ((command != SPXMATCH_CMD_GET_PEER && command != SPXMATCH_CMD_CONNECT)
        || index >= SPXMATCH_MAX_PEERS) return SPXN_EINVAL;
    return spxmatch_private_match_request(socket, command, 0u, code, index, revision);
}
