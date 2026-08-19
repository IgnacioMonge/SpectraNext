#include "spxtime.h"

#include "spxudp.h"

#define NTP_TX_SECONDS 40u

static const uint8_t epoch_2018[4] = { 0xDDu, 0xF3u, 0xF8u, 0x80u };
static const uint8_t year_normal[4] = { 0x01u, 0xE1u, 0x33u, 0x80u };
static const uint8_t year_leap[4] = { 0x01u, 0xE2u, 0x85u, 0x00u };
static const uint8_t day_seconds[4] = { 0x00u, 0x01u, 0x51u, 0x80u };
static const uint8_t hour_seconds[4] = { 0x00u, 0x00u, 0x0Eu, 0x10u };
static const uint8_t minute_seconds[4] = { 0x00u, 0x00u, 0x00u, 0x3Cu };

static const uint8_t month_days_normal[12] = {
    31u, 28u, 31u, 30u, 31u, 30u, 31u, 31u, 30u, 31u, 30u, 31u
};

static uint8_t compare4(const uint8_t *left, const uint8_t *right)
{
    uint8_t i;

    for (i = 0u; i < 4u; ++i) {
        if (left[i] < right[i]) return 0u;
        if (left[i] > right[i]) return 2u;
    }
    return 1u;
}

static uint8_t subtract4(uint8_t *left, const uint8_t *right)
{
    uint8_t i = 4u;
    uint8_t borrow = 0u;

    while (i) {
        uint8_t a;
        uint8_t b;

        --i;
        a = left[i];
        b = right[i];
        left[i] = (uint8_t)(a - b - borrow);
        borrow = (uint8_t)(borrow ? a <= b : a < b);
    }
    return borrow;
}

static uint8_t leap_year(uint8_t year2)
{
    if (year2 == 100u) return 0u;
    return (uint8_t)((year2 & 3u) == 0u);
}

static uint8_t days_in_month(uint8_t year2, uint8_t month)
{
    uint8_t days = month_days_normal[month - 1u];

    if (month == 2u && leap_year(year2)) ++days;
    return days;
}

static uint8_t same_ip(const uint8_t *left, const uint8_t *right)
{
    uint8_t i;

    for (i = 0u; i < 4u; ++i) {
        if (left[i] != right[i]) return 0u;
    }
    return 1u;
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
        ((packet[0] & 7u) != 4u && (packet[0] & 7u) != 5u) ||
        packet[1] == 0u || packet[1] > 15u) {
        return SPXTIME_EPACKET;
    }

    for (i = 0u; i < 4u; ++i) seconds[i] = packet[NTP_TX_SECONDS + i];
    if (compare4(seconds, epoch_2018) == 0u) return SPXTIME_EPACKET;
    (void)subtract4(seconds, epoch_2018);

    for (;;) {
        const uint8_t *span = leap_year(year2) ? year_leap : year_normal;

        if (compare4(seconds, span) == 0u) break;
        (void)subtract4(seconds, span);
        if (++year2 > 127u) return SPXTIME_EPACKET;
    }
    while (month <= 12u) {
        uint8_t count = days_in_month(year2, month);

        for (i = 0u; i < count; ++i) {
            if (compare4(seconds, day_seconds) == 0u) goto calendar_time;
            (void)subtract4(seconds, day_seconds);
            ++day;
        }
        ++month;
        day = 1u;
    }
    return SPXTIME_EPACKET;

calendar_time:
    while (compare4(seconds, hour_seconds)) {
        (void)subtract4(seconds, hour_seconds);
        ++hour;
    }
    while (compare4(seconds, minute_seconds)) {
        (void)subtract4(seconds, minute_seconds);
        ++minute;
    }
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
    int16_t result;
    uint8_t i;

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
                same_ip(source.ip4be, destination.ip4be)) {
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
