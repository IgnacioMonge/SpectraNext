#include "spxudp_members.h"

int16_t spxudp_sendto(struct spxudp_socket *socket, const void *buffer,
                      uint16_t length,
                      const struct spxudp_endpoint *destination) SPXN_CALLEE
{
    return spxudp_private_datagram_io(socket, (void *)buffer, length,
                       (struct spxudp_endpoint *)destination,
                       ROM_SENDTO, 0u);
}
