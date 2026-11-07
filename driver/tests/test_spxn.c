/* Host tests for the backend's rules (docs/driver.md).
 *
 *   make test
 *
 * These cover what the ROM cannot get wrong for us: state gating,
 * rollback on failure, the poll-before-recv rule, short sends, and the
 * promise that a failed call leaks no handle.
 */

#include "fake_rom.h"
#include "../spxn_internal.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static const uint8_t ip[4] = { 192, 0, 2, 211 };

static void fill_status_ip(void *arg)
{
    struct spxn_status *status = arg;

    memcpy(status->ip4host, ip, sizeof ip);
}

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
    struct spxn_status status;

    driver_reset(0);                       /* a classic Spectranet */
    assert(spxn_detect() == 0);
    assert(spxn_status(&status) == SPXN_ENOTSUP);
    assert(spxn_connect(ip, 1883) == SPXN_ENOTSUP);
    assert(spxn_listen(1883) == SPXN_ENOTSUP);
    assert(fake_rom_position() == 0);      /* nothing reached the ROM */

    driver_reset(-1);                      /* no cartridge at all */
    assert(spxn_connect(ip, 1883) == SPXN_ENOTSUP);
    assert(spxn_connect(ip, 443) == SPXN_ENOTSUP);
    assert(fake_rom_position() == 0);
}

static void test_controller_status(void)
{
    struct spxn_status status = { 0 };
    struct rom_step s = { 0 };

    driver_reset(1);
    s.addr = ROM_SPECTRANEXT;
    s.check_a = 1;
    s.want_a = 0;
    s.check_de = 1;
    s.want_de = (uint16_t)(uintptr_t)status.ip4host;
    s.out_bc = 0x0203;                     /* B controller, C Wi-Fi */
    s.fill = fill_status_ip;
    s.fill_arg = &status;
    fake_rom_expect(s);

    assert(spxn_status(&status) == SPXN_OK);
    assert(status.controller == 2);
    assert(status.wifi == 3);
    assert(memcmp(status.ip4host, ip, sizeof ip) == 0);
    assert(fake_rom_drained());

    s.carry = 1;
    s.out_a = 0xFF;
    fake_rom_expect(s);
    assert(spxn_status(&status) == SPXN_EROM);
    assert(spxn_rom_error() == 0xFF);
    assert(fake_rom_drained());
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

    /* A zero-size recv never reaches ROM RECV (it would copy 64 KiB) and
       keeps the grant for the next real read. */
    expect(ROM_POLLFD, 0, 0, SPXN_POLLIN);
    assert(spxn_poll() == SPXN_POLLIN);
    assert(spxn_recv(buf, 0u) == 0);
    expect(ROM_RECV, 0, 0, 1);
    assert(spxn_recv(buf, sizeof buf) == 1);

    /* One ROM SEND carries at most SPXN_SEND_MAX bytes. */
    {
        static const char big[3000];
        struct rom_step s = { 0 };
        s.addr = ROM_SEND;
        s.check_bc = 1;
        s.want_bc = SPXN_SEND_MAX;
        s.out_bc = SPXN_SEND_MAX;
        fake_rom_expect(s);
        assert(spxn_send(big, sizeof big) == (int16_t)SPXN_SEND_MAX);
    }

    /* A short send is success, not an error. */
    expect(ROM_SEND, 0, 0, 3);
    assert(spxn_send("hello", 5) == 3);

    expect(ROM_SEND, 0, 0, 6);
    assert(spxn_send("hello", 5) == SPXN_EPROTO);

    expect(ROM_POLLFD, 0, 0, SPXN_POLLIN);
    assert(spxn_poll() == SPXN_POLLIN);
    expect(ROM_RECV, 0, 0, sizeof buf + 1u);
    assert(spxn_recv(buf, sizeof buf) == SPXN_EPROTO);

    expect(ROM_CLOSE, 0, 0, 0);
    spxn_close();
    assert(fake_rom_drained());
}

/* GETHOSTBYNAME leaves DE at the caller's buffer. With D = $FF, firmware 1.2
   SOCKET reads E as a backend selector, so a stack buffer could open TLS. */
static void test_socket_clears_stale_selector(void)
{
    struct rom_step s = { 0 };

    driver_reset(1);
    spxn_regs.de = 0xFFF0u;
    s.addr = ROM_SOCKET;
    s.check_de = 1;
    s.want_de = 0u;
    s.out_a = 7;
    fake_rom_expect(s);
    expect(ROM_CONNECT, 0, 7, 0);
    assert(spxn_connect(ip, 1883) == SPXN_OK);
    expect(ROM_CLOSE, 0, 0, 0);
    spxn_close();
    assert(fake_rom_drained());
}

/* spxmatch opens the socket itself, without ROM CONNECT; the driver adopts
   it as the connected stream. */
static void test_adopt_stream(void)
{
    struct rom_step s = { 0 };
    char buf[8];

    driver_reset(1);
    assert(spxn_internal_require_closed() == SPXN_OK);
    spxn_internal_adopt_stream(5);
    assert(spxn_internal_require_closed() == SPXN_EBADSTATE);
    assert(spxn_connect(ip, 1883) == SPXN_EBADSTATE);
    assert(spxn_recv(buf, sizeof buf) == SPXN_EPOLLIN);
    assert(fake_rom_position() == 0);

    s.addr = ROM_POLLFD;
    s.check_a = 1;
    s.want_a = 5;
    s.out_bc = SPXN_POLLCON;
    fake_rom_expect(s);
    assert(spxn_poll() == 0);
    assert(spxn_recv(buf, sizeof buf) == SPXN_EPOLLIN);

    s.out_bc = SPXN_POLLCON | SPXN_POLLIN;
    fake_rom_expect(s);
    assert(spxn_poll() == SPXN_POLLIN);

    s.addr = ROM_RECV;
    s.out_bc = 3;
    fake_rom_expect(s);
    assert(spxn_recv(buf, sizeof buf) == 3);

    s.addr = ROM_SEND;
    s.out_bc = 2;
    fake_rom_expect(s);
    assert(spxn_send("hi", 2) == 2);

    s = (struct rom_step){ 0 };
    s.addr = ROM_CLOSE;
    s.check_a = 1;
    s.want_a = 5;
    fake_rom_expect(s);
    spxn_close();
    assert(fake_rom_drained());
    assert(spxn_internal_require_closed() == SPXN_OK);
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
    /* An outbound stream keeps CON raised: it must read as idle. */
    expect(ROM_POLLFD, 0, 0, SPXN_POLLCON);
    assert(spxn_poll() == 0);
    expect(ROM_POLLFD, 0, 0, SPXN_POLLCON | SPXN_POLLIN);
    assert(spxn_poll() == SPXN_POLLIN);

    expect(ROM_POLLFD, 0, 0, SPXN_POLLHUP);
    assert(spxn_poll() == SPXN_POLLHUP);
    expect(ROM_POLLFD, 0, 0, SPXN_POLLIN | SPXN_POLLHUP);
    assert(spxn_poll() == (SPXN_POLLIN | SPXN_POLLHUP));
    expect(ROM_POLLFD, 0, 0, SPXN_POLLCON | SPXN_POLLIN | SPXN_POLLHUP | SPXN_POLLNVAL);
    assert(spxn_poll() == (SPXN_POLLIN | SPXN_POLLHUP | SPXN_POLLNVAL));

    expect(ROM_CLOSE, 0, 0, 0);
    spxn_close();
    assert(fake_rom_drained());
}

static void test_poll_replaces_receive_grant(void)
{
    static const struct {
        uint8_t zero;
        uint8_t carry;
        uint16_t flags;
        int16_t poll_rc;
        int16_t recv_rc;
    } cases[] = {
        { 1u, 0u, 0u,                         0, SPXN_EPOLLIN },
        { 0u, 1u, 0u,                 SPXN_EROM, SPXN_EPOLLIN },
        { 0u, 0u, SPXN_POLLHUP,     SPXN_POLLHUP, SPXN_EPOLLIN },
        { 0u, 0u, SPXN_POLLCON,                0, SPXN_EPOLLIN },
        { 0u, 0u, SPXN_POLLCON | SPXN_POLLIN, SPXN_POLLIN,   1 },
        { 0u, 0u, SPXN_POLLIN,       SPXN_POLLIN,             1 },
        { 0u, 0u, SPXN_POLLIN | SPXN_POLLHUP,
                  SPXN_POLLIN | SPXN_POLLHUP,                 1 },
    };
    char byte;

    driver_reset(1);
    expect(ROM_SOCKET, 0, 3, 0);
    expect(ROM_CONNECT, 0, 0, 0);
    assert(spxn_connect(ip, 6667) == SPXN_OK);

    for (size_t i = 0; i < sizeof cases / sizeof cases[0]; ++i) {
        expect(ROM_POLLFD, 0, 0, SPXN_POLLIN);
        assert(spxn_poll() == SPXN_POLLIN);

        struct rom_step poll = { 0 };
        poll.addr = ROM_POLLFD;
        poll.carry = cases[i].carry;
        poll.zero = cases[i].zero;
        poll.out_bc = cases[i].flags;
        fake_rom_expect(poll);
        assert(spxn_poll() == cases[i].poll_rc);
        if (cases[i].recv_rc >= 0)
            expect(ROM_RECV, 0, 0, (uint16_t)cases[i].recv_rc);
        assert(spxn_recv(&byte, 1u) == cases[i].recv_rc);
        assert(spxn_recv(&byte, 1u) == SPXN_EPOLLIN);
    }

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

static void test_listen_accept_and_stream(void)
{
    driver_reset(1);

    expect(ROM_SOCKET, 0, 2, 0);
    expect(ROM_BIND, 0, 0, 0);
    expect(ROM_LISTEN, 0, 0, 0);
    assert(spxn_listen(2000) == SPXN_OK);

    struct rom_step poll_listener = { 0 };
    poll_listener.addr = ROM_POLLFD;
    poll_listener.check_a = 1;
    poll_listener.want_a = 2;
    poll_listener.out_bc = SPXN_POLLCON;
    fake_rom_expect(poll_listener);
    assert(spxn_poll() == SPXN_POLLCON);

    struct rom_step accept_peer = { 0 };
    accept_peer.addr = ROM_ACCEPT;
    accept_peer.check_a = 1;
    accept_peer.want_a = 2;
    accept_peer.out_a = 3;
    fake_rom_expect(accept_peer);
    assert(spxn_accept() == SPXN_OK);

    struct rom_step poll_peer = { 0 };
    poll_peer.addr = ROM_POLLFD;
    poll_peer.check_a = 1;
    poll_peer.want_a = 3;
    poll_peer.out_bc = SPXN_POLLIN;
    fake_rom_expect(poll_peer);
    assert(spxn_poll() == SPXN_POLLIN);

    char byte;
    struct rom_step recv_peer = { 0 };
    recv_peer.addr = ROM_RECV;
    recv_peer.check_a = 1;
    recv_peer.want_a = 3;
    recv_peer.out_bc = 1;
    fake_rom_expect(recv_peer);
    assert(spxn_recv(&byte, 1) == 1);

    struct rom_step send_peer = { 0 };
    send_peer.addr = ROM_SEND;
    send_peer.check_a = 1;
    send_peer.want_a = 3;
    send_peer.out_bc = 1;
    fake_rom_expect(send_peer);
    assert(spxn_send("R", 1) == 1);

    /* Listener first: closing the stream first would re-listen a
       deferred listener on the freed bank. */
    struct rom_step close_listener = { 0 };
    close_listener.addr = ROM_CLOSE;
    close_listener.check_a = 1;
    close_listener.want_a = 2;
    fake_rom_expect(close_listener);

    struct rom_step close_peer = { 0 };
    close_peer.addr = ROM_CLOSE;
    close_peer.check_a = 1;
    close_peer.want_a = 3;
    fake_rom_expect(close_peer);
    spxn_close();
    assert(fake_rom_drained());
}

static void test_failed_accept_keeps_listener(void)
{
    driver_reset(1);

    expect(ROM_SOCKET, 0, 2, 0);
    expect(ROM_BIND, 0, 0, 0);
    expect(ROM_LISTEN, 0, 0, 0);
    assert(spxn_listen(2000) == SPXN_OK);

    struct rom_step accept_peer = { 0 };
    accept_peer.addr = ROM_ACCEPT;
    accept_peer.check_a = 1;
    accept_peer.want_a = 2;
    accept_peer.carry = 1;
    accept_peer.out_a = 0xFA;
    fake_rom_expect(accept_peer);
    assert(spxn_accept() == SPXN_EROM);
    assert(spxn_rom_error() == 0xFA);

    struct rom_step close_listener = { 0 };
    close_listener.addr = ROM_CLOSE;
    close_listener.check_a = 1;
    close_listener.want_a = 2;
    fake_rom_expect(close_listener);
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

    /* Op 5 copies 64 bytes: 63 characters still fit, 64 never reach it. */
    {
        char name[SPXN_HOST_MAX + 2u];
        memset(name, 'a', sizeof name - 1u);
        name[sizeof name - 1u] = '\0';
        assert(spxn_resolve(name, out) == SPXN_EINVAL);
        name[SPXN_HOST_MAX] = '\0';
        fake_rom_expect(s);
        assert(spxn_resolve(name, out) == SPXN_OK);
        assert(fake_rom_drained());
    }
}

static void test_rom_error_latch_controls(void)
{
    fake_rom_reset(1);
    spxn_rom_error_set(0xE6u);
    assert(spxn_rom_error() == 0xE6u);
    spxn_rom_error_clear();
    assert(spxn_rom_error() == 0u);
}

static void expect_single_fd(uint16_t addr, uint16_t result)
{
    struct rom_step s = { 0 };
    s.addr = addr;
    s.check_a = 1;
    s.want_a = 0x15;
    s.out_bc = result;
    fake_rom_expect(s);
}

static void test_accept_single(void)
{
    char byte;
    driver_reset(1);
    assert(spxn_accept_single() == SPXN_EBADSTATE);
    for (int round = 0; round < 8; ++round) {
        expect(ROM_SOCKET, 0, 0x15, 0);
        expect(ROM_BIND, 0, 0, 0);
        expect(ROM_LISTEN, 0, 0, 0);
        assert(spxn_listen(2000) == SPXN_OK);

        expect_single_fd(ROM_POLLFD, 0);
        assert(spxn_accept_single() == SPXN_EBADSTATE);
        expect_single_fd(ROM_POLLFD, SPXN_POLLIN);
        assert(spxn_accept_single() == SPXN_EBADSTATE);
        expect_single_fd(ROM_POLLFD, SPXN_POLLCON | SPXN_POLLNVAL);
        assert(spxn_accept_single() == SPXN_EBADSTATE);
        expect(ROM_POLLFD, 1, 0xef, 0);
        assert(spxn_accept_single() == SPXN_EROM);
        assert(spxn_rom_error() == 0xef);

        expect_single_fd(ROM_POLLFD, SPXN_POLLCON | SPXN_POLLIN | SPXN_POLLHUP);
        assert(spxn_accept_single() == SPXN_OK);
        assert(spxn_accept_single() == SPXN_EBADSTATE);
        assert(spxn_recv(&byte, 1) == SPXN_EPOLLIN);
        expect_single_fd(ROM_POLLFD, SPXN_POLLCON);
        assert(spxn_poll() == 0);
        assert(spxn_recv(&byte, 1) == SPXN_EPOLLIN);
        expect_single_fd(ROM_POLLFD, SPXN_POLLCON | SPXN_POLLIN | SPXN_POLLHUP);
        assert(spxn_poll() == (SPXN_POLLIN | SPXN_POLLHUP));
        expect_single_fd(ROM_RECV, 1);
        assert(spxn_recv(&byte, 1) == 1);
        expect_single_fd(ROM_SEND, 1);
        assert(spxn_send("R", 1) == 1);
        expect_single_fd(ROM_CLOSE, 0);
        spxn_close();
        spxn_close();
        assert(fake_rom_drained());
        fake_rom_reset(1);
    }
}

int main(void)
{
    test_detect_gates_everything();
    test_controller_status();
    test_connect_and_stream();
    test_poll_idle_and_flags();
    test_poll_replaces_receive_grant();
    test_failed_connect_leaks_nothing();
    test_failed_bind_closes_socket();
    test_listen_accept_and_stream();
    test_accept_single();
    test_failed_accept_keeps_listener();
    test_state_gating();
    test_offloaded_ports_refused();
    test_listen_close_listen();
    test_resolve();
    test_socket_clears_stale_selector();
    test_adopt_stream();
    test_rom_error_latch_controls();

    printf("all driver rules hold\n");
    return 0;
}
