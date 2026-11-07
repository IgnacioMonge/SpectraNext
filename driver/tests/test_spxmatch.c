/* Host tests for the matchmaking host module (docs/driver.md).
 *
 * The mailbox page, the live page-A byte and the socket table are plain
 * arrays here; the scripted ROM checks every SETPAGEA and socket call.
 */

#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static uint8_t mailbox[2048];          /* $1800..$1FFF */
static uint8_t page_a;                 /* $3F06 */
static uint8_t socket_table[256];      /* $3F00 | fd */

#define SPXMATCH_MAILBOX      mailbox
#define SPXMATCH_PAGE_A       page_a
#define SPXMATCH_SOCKET_TABLE socket_table
#include "../spxmatch.c"

#include "fake_rom.h"

uint8_t spxn_rom_held = 1u;            /* the consumer's held burst */

#ifdef SPXMATCH_CHANNEL1
#define COMMAND   0x3FCu              /* $1FFC */
#define STATUS    0x3FDu              /* $1FFD */
#else
#define COMMAND   0x7FEu              /* $1FFE */
#define STATUS    0x7FFu              /* $1FFF */
#endif
#define UNTOUCHED 0xA5u

static uint8_t controller_page = 0x48u;
static uint8_t live_page = 0x05u;     /* whatever page A held before */
static uint8_t ip[4];

/* SETPAGEA writes the live page byte, as the ROM does. */
static void write_page(void *arg)
{
    page_a = *(uint8_t *)arg;
}

static void expect_setpage(uint8_t *page, uint8_t carry)
{
    struct rom_step s = { 0 };

    s.addr = ROM_SETPAGEA;
    s.check_a = 1u;
    s.want_a = *page;
    s.carry = carry;
    if (!carry) {
        s.fill = write_page;
        s.fill_arg = page;
    }
    fake_rom_expect(s);
}

static void mailbox_reset(uint8_t status)
{
    fake_rom_reset(1);
    memset(mailbox, UNTOUCHED, sizeof mailbox);
    mailbox[STATUS] = status;
    page_a = live_page;
}

static void assert_mailbox_untouched(void)
{
    size_t i;

    for (i = 0; i < STATUS; ++i) assert(mailbox[i] == UNTOUCHED);
}

static void driver_reset(void)
{
    struct rom_step s = { 0 };

    fake_rom_reset(1);
    s.addr = ROM_CLOSE;
    fake_rom_expect(s);
    fake_rom_expect(s);
    spxn_close();
    fake_rom_reset(1);
}

static void expect_open(const char *host, uint8_t fd)
{
    struct rom_step s = { 0 };

    s.addr = ROM_GETHOSTBYNAME;
    s.check_hl = 1u;
    s.want_hl = (uint16_t)(uintptr_t)host;
    s.check_de = 1u;
    s.want_de = (uint16_t)(uintptr_t)ip;
    s.out_de = 0xFFF0u;                /* the real ROM leaves DE at ip4be */
    fake_rom_expect(s);

    s = (struct rom_step){ 0 };
    s.addr = ROM_SOCKET;
    s.check_bc = 1u;
    s.want_bc = SOCK_STREAM;
    s.check_de = 1u;
    s.want_de = 0u;
    s.out_a = fd;
    fake_rom_expect(s);
}

static void expect_close(uint8_t fd)
{
    struct rom_step s = { 0 };

    s.addr = ROM_CLOSE;
    s.check_a = 1u;
    s.want_a = fd;
    fake_rom_expect(s);
}

static void test_open_index(void)
{
    static const char host[] = "demoapp1@match.spx";
    static const struct { uint8_t entry; int16_t result; } cases[] = {
        { 0x16u, 2 }, { 0x14u, 0 }, { 0x17u, 3 },
        { 0x00u, SPXN_EPROTO }, { 0x13u, SPXN_EPROTO }, { 0x18u, SPXN_EPROTO },
    };
    size_t i;

    for (i = 0; i < sizeof cases / sizeof cases[0]; ++i) {
        driver_reset();
        socket_table[5] = cases[i].entry;
        expect_open(host, 5u);
        if (cases[i].result < 0) expect_close(5u);
        assert(spxmatch_open(host, ip) == cases[i].result);
        assert(fake_rom_drained());
        if (cases[i].result >= 0) {
            /* The socket is the driver's connected stream, and a second
               open stops before any ROM call. */
            assert(spxn_internal_require_closed() == SPXN_EBADSTATE);
            assert(spxmatch_socket_index() == cases[i].result);
            assert(spxmatch_open(host, ip) == SPXN_EBADSTATE);
            assert(fake_rom_drained());
            expect_close(5u);
            spxn_close();
            assert(fake_rom_drained());
        }
        assert(spxn_internal_require_closed() == SPXN_OK);
    }
}

static void test_current_socket_index(void)
{
    struct rom_step s = { 0 };
    uint8_t index;
    int calls;

    driver_reset();
    memset(socket_table, 0x16, sizeof socket_table);
    assert(spxmatch_socket_index() == SPXN_EBADSTATE);
    assert(fake_rom_position() == 0);

    /* Guest fd 7 maps to hardware 3; CONNECT clobbers A independently. */
    s.addr = ROM_SOCKET;
    s.out_a = 7u;
    fake_rom_expect(s);
    s.addr = ROM_CONNECT;
    s.out_a = 0xE1u;
    fake_rom_expect(s);
    assert(spxn_connect(ip, 0u) == SPXN_OK);
    calls = fake_rom_position();
    for (index = 0; index < 4u; ++index) {
        socket_table[7] = (uint8_t)(0x14u + index);
        assert(spxmatch_socket_index() == index);
        assert(fake_rom_position() == calls);
    }
    socket_table[7] = 0x13u;
    assert(spxmatch_socket_index() == SPXN_EPROTO);
    socket_table[7] = 0x18u;
    assert(spxmatch_socket_index() == SPXN_EPROTO);
    assert(fake_rom_position() == calls);
    expect_close(7u);
    spxn_close();
    assert(fake_rom_drained());
    assert(spxmatch_socket_index() == SPXN_EBADSTATE);

    driver_reset();
    s = (struct rom_step){ 0 };
    s.addr = ROM_SOCKET;
    s.out_a = 9u;
    fake_rom_expect(s);
    s.addr = ROM_BIND;
    fake_rom_expect(s);
    s.addr = ROM_LISTEN;
    fake_rom_expect(s);
    assert(spxn_listen(1234u) == SPXN_OK);
    assert(spxmatch_socket_index() == SPXN_EBADSTATE);
    assert(fake_rom_drained());
    expect_close(9u);
    spxn_close();
    assert(fake_rom_drained());
}

static void test_open_failures(void)
{
    static const char host[] = "demoapp1@match.spx";
    struct rom_step s = { 0 };

    driver_reset();
    fake_rom_reset(0);
    assert(spxmatch_open(host, ip) == SPXN_ENOTSUP);
    assert(fake_rom_position() == 0);

    fake_rom_reset(1);
    s.addr = ROM_GETHOSTBYNAME;
    s.carry = 1u;
    fake_rom_expect(s);
    assert(spxmatch_open(host, ip) == SPXN_EROM);
    assert(fake_rom_drained());

    s.addr = ROM_GETHOSTBYNAME;
    s.carry = 0u;
    fake_rom_expect(s);
    s.addr = ROM_SOCKET;
    s.carry = 1u;
    fake_rom_expect(s);
    assert(spxmatch_open(host, ip) == SPXN_EROM);
    assert(fake_rom_drained());
    assert(spxn_internal_require_closed() == SPXN_OK);
}

static void test_send_request(void)
{
    static const char name[] = "IGNACIO (W)";
    size_t i;

    mailbox_reset(0u);
    expect_setpage(&controller_page, 0u);
    expect_setpage(&live_page, 0u);
    assert(spxmatch_send(2u, SPXMATCH_CMD_SET_NAME, SPXMATCH_POLL, name)
           == SPXN_OK);
    assert(fake_rom_drained());
    assert(page_a == live_page);
    assert(mailbox[0] == 2u);
    assert(mailbox[1] == 0u);
    for (i = 2; i < 5; ++i) assert(mailbox[i] == 0u);
    assert(memcmp(&mailbox[5], name, sizeof name) == 0);
    for (i = 5 + sizeof name; i <= 28; ++i) assert(mailbox[i] == 0u);
    assert(mailbox[29] == UNTOUCHED);  /* the request is 29 bytes */
    assert(mailbox[STATUS] == 0xFFu);
    assert(mailbox[COMMAND] == 19u);

    /* NULL text sends an empty field; the action lands at +1. */
    mailbox_reset(0u);
    expect_setpage(&controller_page, 0u);
    expect_setpage(&live_page, 0u);
    assert(spxmatch_send(1u, SPXMATCH_CMD_MATCH, SPXMATCH_CANCEL, NULL)
           == SPXN_OK);
    assert(fake_rom_drained());
    assert(mailbox[0] == 1u);
    assert(mailbox[1] == 1u);
    for (i = 2; i <= 28; ++i) assert(mailbox[i] == 0u);
    assert(mailbox[STATUS] == 0xFFu);
    assert(mailbox[COMMAND] == 16u);

    /* MATCH leave is action 2. */
    mailbox_reset(0u);
    expect_setpage(&controller_page, 0u);
    expect_setpage(&live_page, 0u);
    assert(spxmatch_send(3u, SPXMATCH_CMD_MATCH, SPXMATCH_LEAVE, NULL)
           == SPXN_OK);
    assert(fake_rom_drained());
    assert(mailbox[0] == 3u);
    assert(mailbox[1] == 2u);
    assert(mailbox[COMMAND] == 16u);
}

static void test_send_busy(void)
{
    mailbox_reset(0xFFu);
    expect_setpage(&controller_page, 0u);
    expect_setpage(&live_page, 0u);
    assert(spxmatch_send(2u, SPXMATCH_CMD_SET_NAME, SPXMATCH_POLL, "X")
           == SPXN_EBADSTATE);
    assert(fake_rom_drained());
    assert(page_a == live_page);
    assert_mailbox_untouched();
    assert(mailbox[STATUS] == 0xFFu);
}

static void test_status_values(void)
{
    static const struct { uint8_t status; int16_t result; } cases[] = {
        { 0xFFu, SPXMATCH_BUSY }, { 1u, SPXN_EROM }, { 2u, SPXN_EROM },
        { 0u, SPXMATCH_STAGE_CONNECTED },
    };
    size_t i;

    for (i = 0; i < sizeof cases / sizeof cases[0]; ++i) {
        mailbox_reset(cases[i].status);
        mailbox[0] = SPXMATCH_STAGE_CONNECTED;
        expect_setpage(&controller_page, 0u);
        expect_setpage(&live_page, 0u);
        assert(spxmatch_status() == cases[i].result);
        assert(fake_rom_drained());
        assert(page_a == live_page);
    }
}

static void test_long_text(void)
{
    static const char text[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123";

    assert(sizeof text == 31u);
    mailbox_reset(0u);
    expect_setpage(&controller_page, 0u);
    expect_setpage(&live_page, 0u);
    assert(spxmatch_send(0u, SPXMATCH_CMD_SET_NAME, SPXMATCH_POLL, text)
           == SPXN_OK);
    assert(fake_rom_drained());
    assert(memcmp(&mailbox[5], text, SPXMATCH_NAME_MAX) == 0);
    assert(mailbox[5 + SPXMATCH_NAME_MAX] == 0u);
    assert(mailbox[29] == UNTOUCHED);
}

/* Page A is restored on every path, even when the map reports carry. */
static void test_page_restored_on_failure(void)
{
    mailbox_reset(0u);
    expect_setpage(&controller_page, 1u);
    expect_setpage(&live_page, 1u);    /* restore carry is ignored */
    assert(spxmatch_send(2u, SPXMATCH_CMD_MATCH, SPXMATCH_POLL, NULL)
           == SPXN_EROM);
    assert(fake_rom_drained());
    assert_mailbox_untouched();
    assert(mailbox[STATUS] == 0u);

    mailbox_reset(0u);
    expect_setpage(&controller_page, 1u);
    expect_setpage(&live_page, 0u);
    assert(spxmatch_status() == SPXN_EROM);
    assert(fake_rom_drained());

    mailbox_reset(0u);
    expect_setpage(&controller_page, 0u);
    expect_setpage(&live_page, 1u);
    assert(spxmatch_send(2u, SPXMATCH_CMD_MATCH, SPXMATCH_POLL, NULL)
           == SPXN_OK);
    assert(fake_rom_drained());
}

static void test_peer_requests_and_snapshot(void)
{
    struct spxmatch_snapshot out;
    unsigned i;

    mailbox_reset(0u);
    expect_setpage(&controller_page, 0u);
    expect_setpage(&live_page, 0u);
    assert(spxmatch_select(2u, SPXMATCH_CMD_CONNECT, 8u, 0xABCDu, 0) == SPXN_OK);
    assert(mailbox[0] == 2 && mailbox[1] == 0 && mailbox[2] == 8);
    assert(mailbox[3] == 0xCD && mailbox[4] == 0xAB);
    for (i = 5; i < 29; ++i) assert(mailbox[i] == 0);
    assert(mailbox[COMMAND] == SPXMATCH_CMD_CONNECT);
    assert(mailbox[STATUS] == 0xFF && page_a == live_page);
    assert(fake_rom_drained());
    assert(spxmatch_select(0, SPXMATCH_CMD_MATCH, 0, 0, 0) == SPXN_EINVAL);
    assert(spxmatch_select(0, SPXMATCH_CMD_GET_PEER, 9, 0, 0) == SPXN_EINVAL);

    /* CONNECT carries the joining code in the request text. */
    mailbox_reset(0u);
    expect_setpage(&controller_page, 0u);
    expect_setpage(&live_page, 0u);
    assert(spxmatch_select(1u, SPXMATCH_CMD_CONNECT, 0u, 7u, "7Q2X") == SPXN_OK);
    assert(memcmp(mailbox + 5, "7Q2X\0", 5) == 0 && mailbox[2] == 0);
    assert(mailbox[COMMAND] == SPXMATCH_CMD_CONNECT && page_a == live_page);
    assert(fake_rom_drained());

    mailbox_reset(0u);
    mailbox[0] = 1; mailbox[1] = 9;
    mailbox[2] = 0xCD; mailbox[3] = 0xAB;
    memset(mailbox + 28, 'C', 5);
    memset(mailbox + 130, 'D', 65);
    memset(mailbox + 195, 'N', 24);
    mailbox[219] = 1;
    expect_setpage(&controller_page, 0u);
    expect_setpage(&live_page, 0u);
    assert(spxmatch_read(&out) == 1);
    assert(out.count == 9 && out.revision == 0xABCD);
    assert(out.device[63] == 'D' && out.device[64] == 0);
    assert(out.name[22] == 'N' && out.name[23] == 0);
    assert(out.requires_code == 1 && page_a == live_page);
    assert(memcmp(out.code, "CCCCC\0", 6) == 0);
    assert(fake_rom_drained());

    for (i = 0; i < 4; ++i) {
        mailbox_reset(i == 0 ? 0xFF : (i == 1 ? 1 : 0));
        memset(&out, UNTOUCHED, sizeof out);
        mailbox[0] = 1; mailbox[1] = 10;
        expect_setpage(&controller_page, i == 3);
        expect_setpage(&live_page, 0u);
        assert(spxmatch_read(&out) == (i == 0 ? SPXMATCH_BUSY :
               (i == 2 ? SPXN_EPROTO : SPXN_EROM)));
        assert(out.stage == UNTOUCHED && page_a == live_page);
        assert(fake_rom_drained());
    }
}

/* Without a held burst the reads would hit the Spectrum ROM: refuse them
   before any ROM call. */
static void test_requires_held_burst(void)
{
    fake_rom_reset(1);
    spxn_rom_held = 0u;
    assert(spxmatch_status() == SPXN_EROM);
    assert(fake_rom_position() == 0);
    spxn_rom_held = 1u;
}

int main(void)
{
    test_requires_held_burst();
    test_open_index();
    test_current_socket_index();
    test_open_failures();
    test_send_request();
    test_send_busy();
    test_status_values();
    test_long_text();
    test_page_restored_on_failure();
    test_peer_requests_and_snapshot();
    puts("all matchmaking host rules hold");
    return 0;
}
