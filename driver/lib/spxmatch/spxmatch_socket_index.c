#include "spxmatch_members.h"

int16_t spxmatch_socket_index(void)
{
    int16_t fd = spxn_internal_stream_fd();
    uint8_t index;

    if (fd < 0) return fd;
    if (!spxn_rom_held) return SPXN_EBADSTATE;
    index = (uint8_t)(SPXMATCH_SOCKET_TABLE[(uint8_t)fd] - 0x14u);
    return index <= 3u ? (int16_t)index : SPXN_EPROTO;
}
