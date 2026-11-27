#include "spxtime_members.h"

static uint16_t request_token;

int16_t spxtime_sntp(const struct spxtime_request *request) SPXN_FASTCALL
{
    struct spxudp_socket socket;
    struct spxudp_endpoint destination;
    struct spxudp_endpoint source;
    uint16_t ticks;
    uint16_t token;
    int16_t result;
    uint8_t i;
    uint8_t request_timestamp[NTP_TIMESTAMP_SIZE];

    if (!request || !request->host || !request->host[0] ||
        !request->scratch || request->scratch_size < SPXTIME_SNTP_PACKET_SIZE ||
        !request->out) {
        return SPXTIME_EINVAL;
    }

    result = spxn_resolve(request->host, destination.ip4be);
    if (result < 0) return result;
    destination.port = SPXTIME_SNTP_PORT;
    destination.local_port = 0u;

    for (i = 0u; i < SPXTIME_SNTP_PACKET_SIZE; ++i) request->scratch[i] = 0u;
    request->scratch[0] = 0x23u; /* LI=0, VN=4, mode=client. */
    token = ++request_token;
    if (!token) token = ++request_token;
    request->scratch[NTP_TX_SECONDS + 4u] = 'S';
    request->scratch[NTP_TX_SECONDS + 5u] = 'N';
    request->scratch[NTP_TX_SECONDS + 6u] = (uint8_t)(token >> 8);
    request->scratch[NTP_TX_SECONDS + 7u] = (uint8_t)token;
    for (i = 0u; i < NTP_TIMESTAMP_SIZE; ++i) {
        request_timestamp[i] = request->scratch[NTP_TX_SECONDS + i];
    }

    result = spxudp_open(&socket);
    if (result < 0) return result;
    result = spxudp_sendto(&socket, request->scratch,
                           SPXTIME_SNTP_PACKET_SIZE, &destination);
    if (result != (int16_t)SPXTIME_SNTP_PACKET_SIZE) {
        if (result >= 0) result = SPXTIME_EPACKET;
        spxudp_close(&socket);
        return result;
    }

    ticks = request->timeout_ticks;
    while (ticks--) {
        result = spxudp_poll(&socket);
        if (result < 0) break;
        if (result & SPXN_POLLNVAL) {
            result = SPXN_EROM;
            break;
        }
        if (result & SPXN_POLLIN) {
            result = spxudp_recvfrom(&socket, request->scratch,
                                     request->scratch_size < 2048u ?
                                         request->scratch_size : 2047u,
                                     &source);
            if (result < 0) break;
            if (source.port == SPXTIME_SNTP_PORT &&
                source.ip4be[0] == destination.ip4be[0] &&
                source.ip4be[1] == destination.ip4be[1] &&
                source.ip4be[2] == destination.ip4be[2] &&
                source.ip4be[3] == destination.ip4be[3]) {
                if ((request->scratch[0] & 7u) != 4u) {
                    result = SPXTIME_EPACKET;
                } else {
                    for (i = 0u; i < NTP_TIMESTAMP_SIZE; ++i) {
                        if (request->scratch[NTP_ORIGIN_TIMESTAMP + i] !=
                            request_timestamp[i]) {
                            result = SPXTIME_EPACKET;
                            break;
                        }
                    }
                }
                if (result == SPXTIME_EPACKET) {
                    spxudp_close(&socket);
                    return result;
                }
                result = spxtime_parse_sntp(request->scratch,
                                            (uint16_t)result,
                                            request->out);
                spxudp_close(&socket);
                return result;
            }
        }
        spxtime_idle();
    }
    if (result >= 0) result = SPXTIME_ETIMEOUT;
    spxudp_close(&socket);
    return result;
}
