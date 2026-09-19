#include "../spxtime.h"
#include "../spxudp.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static uint8_t reply[48];
static uint8_t reply_ready;
static uint8_t close_count;
static uint16_t idle_count;
static uint16_t last_maximum;
static uint8_t echo_origin;
static uint8_t source_mismatches;
static uint8_t last_request_timestamp[8];

static void reset_fakes(void)
{
    memset(reply, 0, sizeof reply);
    reply_ready = 0u;
    close_count = 0u;
    idle_count = 0u;
    last_maximum = 0u;
    echo_origin = 1u;
    source_mismatches = 0u;
}

static void make_reply(uint32_t raw_seconds)
{
    memset(reply, 0, sizeof reply);
    reply[0] = 0x24u; /* version 4, server */
    reply[1] = 1u;
    reply[40] = (uint8_t)(raw_seconds >> 24);
    reply[41] = (uint8_t)(raw_seconds >> 16);
    reply[42] = (uint8_t)(raw_seconds >> 8);
    reply[43] = (uint8_t)raw_seconds;
}

int16_t spxn_resolve(const char *name, uint8_t *ip4be)
{
    assert(strcmp(name, "clock.test") == 0);
    ip4be[0] = 192u;
    ip4be[1] = 0u;
    ip4be[2] = 2u;
    ip4be[3] = 1u;
    return SPXN_OK;
}

int16_t spxudp_open(struct spxudp_socket *socket)
{
    socket->open = 1u;
    return SPXN_OK;
}

int16_t spxudp_sendto(struct spxudp_socket *socket, const void *buffer,
                      uint16_t length,
                      const struct spxudp_endpoint *destination)
{
    const uint8_t *request = (const uint8_t *)buffer;
    uint8_t i;

    assert(socket->open);
    assert(length == SPXTIME_SNTP_PACKET_SIZE);
    assert(request[0] == 0x23u);
    for (i = 1u; i < 40u; ++i) assert(request[i] == 0u);
    assert(request[40] == 0u && request[41] == 0u &&
           request[42] == 0u && request[43] == 0u);
    assert(request[44] == 'S' && request[45] == 'N');
    assert(request[46] || request[47]);
    memcpy(last_request_timestamp, request + 40u, sizeof last_request_timestamp);
    if (echo_origin) memcpy(reply + 24u, request + 40u, 8u);
    assert(destination->ip4be[0] == 192u);
    assert(destination->port == SPXTIME_SNTP_PORT);
    assert(destination->local_port == 0u);
    return (int16_t)length;
}

int16_t spxudp_poll(struct spxudp_socket *socket)
{
    assert(socket->open);
    if (reply_ready) {
        socket->poll_in = 1u;
        return SPXN_POLLIN;
    }
    return 0;
}

int16_t spxudp_recvfrom(struct spxudp_socket *socket, void *buffer,
                        uint16_t maximum, struct spxudp_endpoint *source)
{
    assert(socket->poll_in && maximum >= sizeof reply);
    last_maximum = maximum;
    socket->poll_in = 0u;
    memcpy(buffer, reply, sizeof reply);
    source->ip4be[0] = source_mismatches ? 198u : 192u;
    source->ip4be[1] = 0u;
    source->ip4be[2] = 2u;
    source->ip4be[3] = 1u;
    source->port = SPXTIME_SNTP_PORT;
    source->local_port = 40000u;
    if (source_mismatches) {
        --source_mismatches;
    } else {
        reply_ready = 0u;
    }
    return (int16_t)sizeof reply;
}

void spxudp_close(struct spxudp_socket *socket)
{
    socket->open = 0u;
    ++close_count;
}

void spxtime_idle(void)
{
    ++idle_count;
}

static uint16_t fat_date(uint16_t year, uint8_t month, uint8_t day)
{
    return (uint16_t)(((year - 1980u) << 9) | ((uint16_t)month << 5) | day);
}

static uint16_t fat_time(uint8_t hour, uint8_t minute, uint8_t second)
{
    return (uint16_t)(((uint16_t)hour << 11) |
                      ((uint16_t)minute << 5) | (second >> 1));
}

static void test_parser_utc_and_leap_day(void)
{
    struct spxtime_result out;

    make_reply(0xEE2F4070u); /* 2026-08-18 20:34:56 UTC */
    assert(spxtime_parse_sntp(reply, sizeof reply, &out) == SPXN_OK);
    assert(out.hour == 20u && out.minute == 34u && out.second == 56u);
    assert(out.fat_date == fat_date(2026u, 8u, 18u));
    assert(out.fat_time == fat_time(20u, 34u, 56u));

    make_reply(0xE98B8B6Cu); /* 2024-02-29 23:02:04 UTC */
    assert(spxtime_parse_sntp(reply, sizeof reply, &out) == SPXN_OK);
    assert(out.hour == 23u && out.minute == 2u && out.second == 4u);
    assert(out.fat_date == fat_date(2024u, 2u, 29u));
}

static void test_parser_exact_boundaries(void)
{
    static const struct {
        uint32_t seconds;
        uint16_t year;
        uint8_t month;
        uint8_t day;
        uint8_t hour;
        uint8_t minute;
    } cases[] = {
        { 0xDDF3F880u, 2018u, 1u, 1u, 0u, 0u },
        { 0xDDF54A00u, 2018u, 1u, 2u, 0u, 0u },
        { 0xDE1CD700u, 2018u, 2u, 1u, 0u, 0u },
        { 0xDFD52C00u, 2019u, 1u, 1u, 0u, 0u },
        { 0xDDF40690u, 2018u, 1u, 1u, 1u, 0u },
        { 0xDDF3F8BCu, 2018u, 1u, 1u, 0u, 1u }
    };
    struct spxtime_result out;
    uint8_t i;

    for (i = 0u; i < (uint8_t)(sizeof cases / sizeof cases[0]); ++i) {
        make_reply(cases[i].seconds);
        assert(spxtime_parse_sntp(reply, sizeof reply, &out) == SPXN_OK);
        assert(out.fat_date == fat_date(cases[i].year, cases[i].month,
                                        cases[i].day));
        assert(out.hour == cases[i].hour && out.minute == cases[i].minute &&
               out.second == 0u);
    }
}

static void test_ntp_era_zero_limit(void)
{
    struct spxtime_result out;

    make_reply(0xFFFFFFFFu);
    assert(spxtime_parse_sntp(reply, sizeof reply, &out) == SPXN_OK);
    assert(out.fat_date == fat_date(2036u, 2u, 7u));
    assert(out.hour == 6u && out.minute == 28u && out.second == 15u);

    make_reply(0u);
    assert(spxtime_parse_sntp(reply, sizeof reply, &out) ==
           SPXTIME_EPACKET);
}

static void test_packet_validation(void)
{
    struct spxtime_result out;

    make_reply(0xEE2F4070u);
    reply[0] = 0xCCu; /* leap indicator 3: unsynchronised */
    assert(spxtime_parse_sntp(reply, sizeof reply, &out) == SPXTIME_EPACKET);
    make_reply(0xEE2F4070u);
    reply[1] = 0u;
    assert(spxtime_parse_sntp(reply, sizeof reply, &out) == SPXTIME_EPACKET);
    make_reply(0xEE2F4070u);
    reply[0] = 0x04u; /* VN=0, server */
    assert(spxtime_parse_sntp(reply, sizeof reply, &out) == SPXTIME_EPACKET);
    make_reply(0xEE2F4070u);
    reply[0] = 0x3Cu; /* VN=7, server */
    assert(spxtime_parse_sntp(reply, sizeof reply, &out) == SPXTIME_EPACKET);
    make_reply(0xEE2F4070u);
    reply[0] = 0x25u; /* parser also supports a valid VN4 broadcast packet */
    assert(spxtime_parse_sntp(reply, sizeof reply, &out) == SPXN_OK);
}

static void test_service_success_and_timeout_close(void)
{
    uint8_t scratch[2048];
    struct spxtime_result out;
    struct spxtime_request request = {
        "clock.test", scratch, sizeof scratch, 3u, &out
    };

    reset_fakes();
    make_reply(0xEE2F4070u);
    reply_ready = 1u;
    assert(spxtime_sntp(&request) == SPXN_OK);
    assert(out.hour == 20u && close_count == 1u && idle_count == 0u);
    assert(last_maximum == 2047u);

    reset_fakes();
    assert(spxtime_sntp(&request) == SPXTIME_ETIMEOUT);
    assert(close_count == 1u && idle_count == 3u);
}

static void test_service_correlates_unicast_response(void)
{
    uint8_t scratch[48];
    uint8_t previous_timestamp[8];
    struct spxtime_result out;
    struct spxtime_request request = {
        "clock.test", scratch, sizeof scratch, 3u, &out
    };

    reset_fakes();
    make_reply(0xEE2F4070u);
    reply_ready = 1u;
    assert(spxtime_sntp(&request) == SPXN_OK);
    memcpy(previous_timestamp, last_request_timestamp, sizeof previous_timestamp);

    reset_fakes();
    make_reply(0xEE2F4070u);
    echo_origin = 0u;
    memcpy(reply + 24u, previous_timestamp, sizeof previous_timestamp);
    reply_ready = 1u;
    assert(spxtime_sntp(&request) == SPXTIME_EPACKET);
    assert(close_count == 1u);

    reset_fakes();
    make_reply(0xEE2F4070u);
    reply[0] = 0x25u; /* broadcast is not a reply to this unicast request */
    reply_ready = 1u;
    assert(spxtime_sntp(&request) == SPXTIME_EPACKET);
    assert(close_count == 1u);

    reset_fakes();
    make_reply(0xEE2F4070u);
    source_mismatches = 1u;
    reply_ready = 1u;
    assert(spxtime_sntp(&request) == SPXN_OK);
    assert(idle_count == 1u && close_count == 1u);
}

int main(void)
{
    test_parser_utc_and_leap_day();
    test_parser_exact_boundaries();
    test_ntp_era_zero_limit();
    test_packet_validation();
    test_service_success_and_timeout_close();
    test_service_correlates_unicast_response();
    puts("all SNTP clock rules hold");
    return 0;
}
