/* Host tests for the backend's rules (docs/driver.md).
 *
 *   make test
 *
 * These cover what the ROM cannot get wrong for us: state gating,
 * rollback on failure, the poll-before-recv rule, short sends, and the
 * promise that a failed call leaks no handle.
 */

#include "fake_rom.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static const uint8_t ip[4] = { 192, 168, 0, 211 };

/* Bring the driver back to CLOSED without asserting on the closes. */
static void driver_reset(int16_t detect)
{
    fake_rom_reset(detect);
    for (int i = 0; i < 2; i++) {
        struct rom_step s = { 0 };
        s.addr = ROM_CLOSE;
        fake_rom_expect(s);
    }
    spxn_close();
    fake_rom_reset(detect);
}

static void expect(uint16_t addr, uint8_t carry, uint8_t out_a, uint16_t out_bc)
{
    struct rom_step s = { 0 };
    s.addr = addr;
    s.carry = carry;
    s.out_a = out_a;
    s.out_bc = out_bc;
    fake_rom_expect(s);
}

static void test_detect_gates_everything(void)
{
    driver_reset(0);                       /* a classic Spectranet */
    assert(spxn_detect() == 0);
    assert(spxn_connect(ip, 1883) == SPXN_ENOTSUP);
    assert(spxn_listen(1883) == SPXN_ENOTSUP);
    assert(fake_rom_position() == 0);      /* nothing reached the ROM */

    driver_reset(-1);                      /* no cartridge at all */
    assert(spxn_connect(ip, 1883) == SPXN_ENOTSUP);
    assert(fake_rom_position() == 0);
}

static void test_connect_and_stream(void)
{
    driver_reset(1);

    expect(ROM_SOCKET, 0, 7, 0);
    expect(ROM_CONNECT, 0, 7, 0);
    assert(spxn_connect(ip, 1883) == SPXN_OK);

    /* recv before poll must not reach the ROM: RECV blocks. */
    char buf[8];
    assert(spxn_recv(buf, sizeof buf) == SPXN_EPOLLIN);

    expect(ROM_POLLFD, 0, 0, SPXN_POLLIN);
    assert(spxn_poll() == SPXN_POLLIN);

    expect(ROM_RECV, 0, 0, 5);
    assert(spxn_recv(buf, sizeof buf) == 5);

    /* One poll permits one recv. */
    assert(spxn_recv(buf, sizeof buf) == SPXN_EPOLLIN);

    /* A short send is success, not an error. */
    expect(ROM_SEND, 0, 0, 3);
    assert(spxn_send("hello", 5) == 3);

    expect(ROM_CLOSE, 0, 0, 0);
    spxn_close();
    assert(fake_rom_drained());
}

static void test_poll_idle_and_flags(void)
{
    driver_reset(1);
    expect(ROM_SOCKET, 0, 3, 0);
    expect(ROM_CONNECT, 0, 0, 0);
    assert(spxn_connect(ip, 6667) == SPXN_OK);

    struct rom_step idle = { 0 };
    idle.addr = ROM_POLLFD;
    idle.zero = 1;
    idle.out_bc = 0xFF;                    /* stale flags must be ignored */
    fake_rom_expect(idle);
    assert(spxn_poll() == 0);

    /* Data and hangup together: drain first, then treat the hangup. */
    expect(ROM_POLLFD, 0, 0, SPXN_POLLIN | SPXN_POLLHUP);
    assert(spxn_poll() == (SPXN_POLLIN | SPXN_POLLHUP));

    char buf[4];
    expect(ROM_RECV, 0, 0, 4);
    assert(spxn_recv(buf, sizeof buf) == 4);

    expect(ROM_CLOSE, 0, 0, 0);
    spxn_close();
    assert(fake_rom_drained());
}

static void test_failed_connect_leaks_nothing(void)
{
    driver_reset(1);

    expect(ROM_SOCKET, 0, 9, 0);
    expect(ROM_CONNECT, 1, 0xFA, 0);       /* ECONNREFUSED */
    struct rom_step close_it = { 0 };
    close_it.addr = ROM_CLOSE;
    close_it.check_a = 1;
    close_it.want_a = 9;                   /* the fd it just opened */
    fake_rom_expect(close_it);

    assert(spxn_connect(ip, 1883) == SPXN_EROM);
    assert(spxn_rom_error() == 0xFA);
    assert(fake_rom_drained());

    /* Still CLOSED, so a second attempt is legal and starts clean. */
    expect(ROM_SOCKET, 0, 4, 0);
    expect(ROM_CONNECT, 0, 0, 0);
    assert(spxn_connect(ip, 1883) == SPXN_OK);

    expect(ROM_CLOSE, 0, 0, 0);
    spxn_close();
}

static void test_failed_bind_closes_socket(void)
{
    driver_reset(1);

    expect(ROM_SOCKET, 0, 5, 0);
    expect(ROM_BIND, 1, 0xFF, 0);
    struct rom_step close_it = { 0 };
    close_it.addr = ROM_CLOSE;
    close_it.check_a = 1;
    close_it.want_a = 5;
    fake_rom_expect(close_it);

    assert(spxn_listen(2000) == SPXN_EROM);
    assert(fake_rom_drained());
}

static void test_listen_accept_closes_listener(void)
{
    driver_reset(1);

    expect(ROM_SOCKET, 0, 2, 0);
    expect(ROM_BIND, 0, 0, 0);
    expect(ROM_LISTEN, 0, 0, 0);
    assert(spxn_listen(2000) == SPXN_OK);

    /* accept without POLLCON must not reach the blocking ROM call. */
    assert(spxn_accept() == SPXN_EBADSTATE);

    expect(ROM_POLLFD, 0, 0, SPXN_POLLCON);
    assert(spxn_poll() == SPXN_POLLCON);

    expect(ROM_ACCEPT, 0, 11, 0);
    struct rom_step close_listener = { 0 };
    close_listener.addr = ROM_CLOSE;
    close_listener.check_a = 1;
    close_listener.want_a = 2;             /* the listener, not the peer */
    fake_rom_expect(close_listener);
    assert(spxn_accept() == SPXN_OK);

    /* Now connected: poll follows the connection fd. */
    struct rom_step poll_conn = { 0 };
    poll_conn.addr = ROM_POLLFD;
    poll_conn.check_a = 1;
    poll_conn.want_a = 11;
    poll_conn.out_bc = SPXN_POLLIN;
    fake_rom_expect(poll_conn);
    assert(spxn_poll() == SPXN_POLLIN);

    struct rom_step close_conn = { 0 };
    close_conn.addr = ROM_CLOSE;
    close_conn.check_a = 1;
    close_conn.want_a = 11;
    fake_rom_expect(close_conn);
    spxn_close();
    assert(fake_rom_drained());
}

static void test_state_gating(void)
{
    driver_reset(1);

    char buf[4];
    assert(spxn_send("x", 1) == SPXN_EBADSTATE);
    assert(spxn_recv(buf, sizeof buf) == SPXN_EBADSTATE);
    assert(spxn_poll() == SPXN_EBADSTATE);
    assert(spxn_accept() == SPXN_EBADSTATE);
    assert(fake_rom_position() == 0);

    expect(ROM_SOCKET, 0, 1, 0);
    expect(ROM_CONNECT, 0, 0, 0);
    assert(spxn_connect(ip, 1883) == SPXN_OK);
    assert(spxn_connect(ip, 1883) == SPXN_EBADSTATE);
    assert(spxn_listen(2000) == SPXN_EBADSTATE);

    expect(ROM_CLOSE, 0, 0, 0);
    spxn_close();
    spxn_close();                          /* legal from CLOSED, and quiet */
    assert(fake_rom_drained());
}

static void test_offloaded_ports_refused(void)
{
    driver_reset(1);
    assert(spxn_connect(ip, 443) == SPXN_EPORT);
    assert(spxn_connect(ip, 22) == SPXN_EPORT);
    assert(fake_rom_position() == 0);

    /* Those are destination-side offloads, so listening is fine. */
    expect(ROM_SOCKET, 0, 6, 0);
    expect(ROM_BIND, 0, 0, 0);
    expect(ROM_LISTEN, 0, 0, 0);
    assert(spxn_listen(443) == SPXN_OK);

    expect(ROM_CLOSE, 0, 0, 0);
    spxn_close();
}

static void test_listen_close_listen(void)
{
    driver_reset(1);
    for (int round = 0; round < 2; round++) {
        expect(ROM_SOCKET, 0, 8, 0);
        expect(ROM_BIND, 0, 0, 0);
        expect(ROM_LISTEN, 0, 0, 0);
        assert(spxn_listen(2000) == SPXN_OK);

        expect(ROM_CLOSE, 0, 0, 0);
        spxn_close();
    }
    assert(fake_rom_drained());
}

static void test_resolve(void)
{
    driver_reset(1);
    uint8_t out[4] = { 0 };

    struct rom_step s = { 0 };
    s.addr = ROM_GETHOSTBYNAME;
    s.check_de = 1;
    s.want_de = (uint16_t)(uintptr_t)out;  /* the buffer we handed over */
    fake_rom_expect(s);
    assert(spxn_resolve("example.net", out) == SPXN_OK);

    struct rom_step bad = { 0 };
    bad.addr = ROM_GETHOSTBYNAME;
    bad.carry = 1;
    bad.out_a = 0xEF;                      /* HOST_NOT_FOUND */
    fake_rom_expect(bad);
    assert(spxn_resolve("nowhere.invalid", out) == SPXN_EROM);
    assert(spxn_rom_error() == 0xEF);
    assert(fake_rom_drained());
}

int main(void)
{
    test_detect_gates_everything();
    test_connect_and_stream();
    test_poll_idle_and_flags();
    test_failed_connect_leaks_nothing();
    test_failed_bind_closes_socket();
    test_listen_accept_closes_listener();
    test_state_gating();
    test_offloaded_ports_refused();
    test_listen_close_listen();
    test_resolve();

    printf("all driver rules hold\n");
    return 0;
}
