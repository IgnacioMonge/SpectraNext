#include "spxtime.h"

#include "spxudp.h"

#define NTP_TX_SECONDS 40u
#define NTP_ORIGIN_TIMESTAMP 24u
#define NTP_TIMESTAMP_SIZE 8u

static uint16_t request_token;

static const uint8_t epoch_2018[4] = { 0xDDu, 0xF3u, 0xF8u, 0x80u };
static const uint8_t year_normal[4] = { 0x01u, 0xE1u, 0x33u, 0x80u };
static const uint8_t year_leap[4] = { 0x01u, 0xE2u, 0x85u, 0x00u };
static const uint8_t day_seconds[4] = { 0x00u, 0x01u, 0x51u, 0x80u };
static const uint8_t hour_seconds[4] = { 0x00u, 0x00u, 0x0Eu, 0x10u };
static const uint8_t minute_seconds[4] = { 0x00u, 0x00u, 0x00u, 0x3Cu };

/* Subtract right from the big-endian left value only when left >= right. */
static uint8_t consume4(uint8_t *left, const uint8_t *right)
{
    uint8_t i;
    uint8_t borrow = 0u;

    for (i = 0u; i < 4u; ++i) {
        if (left[i] < right[i]) return 0u;
        if (left[i] > right[i]) break;
    }

    i = 4u;
    while (i) {
        uint8_t a;
        uint8_t b;

        --i;
        a = left[i];
        b = right[i];
        left[i] = (uint8_t)(a - b - borrow);
        borrow = (uint8_t)(borrow ? a <= b : a < b);
    }
    return 1u;
}

static uint8_t leap_year(uint8_t year2)
{
    return (uint8_t)((year2 & 3u) == 0u);
}

static uint8_t days_in_month(uint8_t year2, uint8_t month)
{
    if (month == 2u) return (uint8_t)(28u + leap_year(year2));
    return (uint8_t)(30u + ((month + (month > 7u)) & 1u));
}

int16_t spxtime_parse_sntp(const uint8_t *packet, uint16_t length,
                           struct spxtime_result *out) SPXN_CALLEE
{
    uint8_t seconds[4];
    uint8_t year2 = 18u;
    uint8_t month = 1u;
    uint8_t day = 1u;
    uint8_t hour = 0u;
    uint8_t minute = 0u;
    uint8_t i;

    if (!packet || !out || length < 48u) {
        return SPXTIME_EINVAL;
    }
    if ((packet[0] & 0xC0u) == 0xC0u ||
        ((packet[0] >> 3) & 7u) < 3u || ((packet[0] >> 3) & 7u) > 4u ||
        ((packet[0] & 7u) != 4u && (packet[0] & 7u) != 5u) ||
        packet[1] == 0u || packet[1] > 15u) {
        return SPXTIME_EPACKET;
    }

    for (i = 0u; i < 4u; ++i) seconds[i] = packet[NTP_TX_SECONDS + i];
    if (!consume4(seconds, epoch_2018)) return SPXTIME_EPACKET;

    for (;;) {
        const uint8_t *span = leap_year(year2) ? year_leap : year_normal;

        if (!consume4(seconds, span)) break;
        ++year2;
    }
    while (consume4(seconds, day_seconds)) {
        if (++day > days_in_month(year2, month)) {
            day = 1u;
            if (++month > 12u) return SPXTIME_EPACKET;
        }
    }

    while (consume4(seconds, hour_seconds)) ++hour;
    while (consume4(seconds, minute_seconds)) ++minute;
    if (seconds[0] || seconds[1] || seconds[2] || seconds[3] >= 60u ||
        hour >= 24u || minute >= 60u) {
        return SPXTIME_EPACKET;
    }

    out->hour = hour;
    out->minute = minute;
    out->second = seconds[3];
    out->fat_date = (uint16_t)(((uint16_t)(year2 + 20u) << 9) |
                               ((uint16_t)month << 5) | day);
    out->fat_time = (uint16_t)(((uint16_t)hour << 11) |
                               ((uint16_t)minute << 5) | (seconds[3] >> 1));
    return SPXN_OK;
}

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
