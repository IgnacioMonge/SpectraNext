#include "../spxn_stream.h"

#include <assert.h>
#include <stdio.h>

static int16_t replies[8];
static uint8_t reply_count;
static uint8_t reply_pos;
static uint8_t idle_count;
static const uint8_t *base;
static uint16_t expected_offsets[8];
static uint16_t expected_lengths[8];

int16_t spxn_send(const void *buf, uint16_t len)
{
    assert(len != 0u);
    assert(reply_pos < reply_count);
    assert((const uint8_t *)buf == base + expected_offsets[reply_pos]);
    assert(len == expected_lengths[reply_pos]);
    return replies[reply_pos++];
}

void spxn_send_idle(void)
{
    ++idle_count;
}

static void reset(void)
{
    reply_count = 0u;
    reply_pos = 0u;
    idle_count = 0u;
    base = 0;
}

static void push(int16_t reply, uint16_t offset, uint16_t len)
{
    replies[reply_count] = reply;
    expected_offsets[reply_count] = offset;
    expected_lengths[reply_count] = len;
    ++reply_count;
}

static void test_zero_is_retryable_backpressure(void)
{
    static const uint8_t text[] = "hello";

    reset();
    base = text;
    push(0, 0u, 5u);
    push(2, 0u, 5u);
    push(3, 2u, 3u);
    assert(spxn_send_all(text, 5u, 2u) == SPXN_OK);
    assert(reply_pos == 3u);
    assert(idle_count == 1u);
}

static void test_zero_budget_is_bounded(void)
{
    static const uint8_t text[] = "x";

    reset();
    base = text;
    push(0, 0u, 1u);
    push(0, 0u, 1u);
    assert(spxn_send_all(text, 1u, 1u) == SPXN_ESENDSTALL);
    assert(reply_pos == 2u);
    assert(idle_count == 1u);
}

static void test_driver_error_is_preserved(void)
{
    static const uint8_t text[] = "x";

    reset();
    base = text;
    push(SPXN_EROM, 0u, 1u);
    assert(spxn_send_all(text, 1u, 3u) == SPXN_EROM);
    assert(idle_count == 0u);
}

static void test_empty_buffer_needs_no_send(void)
{
    reset();
    assert(spxn_send_all(0, 0u, 0u) == SPXN_OK);
    assert(reply_pos == 0u);
    assert(idle_count == 0u);
}

int main(void)
{
    test_zero_is_retryable_backpressure();
    test_zero_budget_is_bounded();
    test_driver_error_is_preserved();
    test_empty_buffer_needs_no_send();
    puts("stream send-all rules hold");
    return 0;
}
