#include "spxudp_members.h"

int16_t spxudp_recvfrom(struct spxudp_socket *socket, void *buffer,
                        uint16_t maximum,
                        struct spxudp_endpoint *source) SPXN_CALLEE
{
    return spxudp_private_datagram_io(socket, buffer, maximum, source, ROM_RECVFROM, 1u);
}
