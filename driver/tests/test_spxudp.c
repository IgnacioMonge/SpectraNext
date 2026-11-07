#include "../spxudp.h"
#include "fake_rom.h"

#include <assert.h>
#include <stdio.h>

static void expect(uint16_t addr, uint8_t carry, uint8_t zero,
                   uint16_t out_bc)
{
    struct rom_step step = {0};

    step.addr = addr;
    step.check_a = 1u;
    step.want_a = 0x31u;
    step.carry = carry;
    step.zero = zero;
    step.out_bc = out_bc;
    fake_rom_expect(step);
}

static void test_udp_register_contract(void)
{
    struct spxudp_socket socket;
    struct spxudp_endpoint endpoint = { { 192u, 0u, 2u, 1u }, 123u, 0u };
    uint8_t buffer[64];
    struct rom_step step = {0};

    fake_rom_reset(1);

    /* A stale D = $FF would make SOCKET read E as a backend selector. */
    spxn_regs.de = 0xFFF0u;
    step.addr = ROM_SOCKET;
    step.check_bc = 1u;
    step.want_bc = SOCK_DGRAM;
    step.check_de = 1u;
    step.want_de = 0u;
    step.out_a = 0x31u;
    fake_rom_expect(step);

    step = (struct rom_step){0};
    step.addr = ROM_SENDTO;
    step.check_a = 1u;
    step.want_a = 0x31u;
    step.check_bc = 1u;
    step.want_bc = sizeof buffer;
    step.check_de = 1u;
    step.want_de = (uint16_t)(uintptr_t)buffer;
    step.check_hl = 1u;
    step.want_hl = (uint16_t)(uintptr_t)&endpoint;
    step.out_bc = sizeof buffer;
    fake_rom_expect(step);

    expect(ROM_POLLFD, 0u, 0u, SPXN_POLLIN);

    step = (struct rom_step){0};
    step.addr = ROM_RECVFROM;
    step.check_a = 1u;
    step.want_a = 0x31u;
    step.check_bc = 1u;
    step.want_bc = sizeof buffer;
    step.check_de = 1u;
    step.want_de = (uint16_t)(uintptr_t)buffer;
    step.check_hl = 1u;
    step.want_hl = (uint16_t)(uintptr_t)&endpoint;
    step.out_bc = 48u;
    fake_rom_expect(step);

    step = (struct rom_step){0};
    step.addr = ROM_CLOSE;
    step.check_a = 1u;
    step.want_a = 0x31u;
    fake_rom_expect(step);

    assert(spxudp_open(&socket) == SPXN_OK);
    assert(spxudp_sendto(&socket, buffer, sizeof buffer, &endpoint) ==
           (int16_t)sizeof buffer);
    assert(spxudp_poll(&socket) == SPXN_POLLIN);
    assert(spxudp_recvfrom(&socket, buffer, sizeof buffer, &endpoint) == 48);
    spxudp_close(&socket);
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
        { 0u, 0u, SPXN_POLLIN,       SPXN_POLLIN,             1 },
        { 0u, 0u, SPXN_POLLIN | SPXN_POLLHUP,
                  SPXN_POLLIN | SPXN_POLLHUP,                 1 },
    };
    struct spxudp_socket socket;
    struct spxudp_endpoint endpoint = { { 192u, 0u, 2u, 1u }, 123u, 0u };
    uint8_t buffer[1];
    struct rom_step step = {0};

    fake_rom_reset(1);
    step.addr = ROM_SOCKET;
    step.out_a = 0x31u;
    fake_rom_expect(step);
    assert(spxudp_open(&socket) == SPXN_OK);

    for (size_t i = 0; i < sizeof cases / sizeof cases[0]; ++i) {
        expect(ROM_POLLFD, 0u, 0u, SPXN_POLLIN);
        assert(spxudp_poll(&socket) == SPXN_POLLIN);

        expect(ROM_POLLFD, cases[i].carry, cases[i].zero, cases[i].flags);
        assert(spxudp_poll(&socket) == cases[i].poll_rc);
        if (cases[i].recv_rc >= 0)
            expect(ROM_RECVFROM, 0u, 0u, (uint16_t)cases[i].recv_rc);
        assert(spxudp_recvfrom(&socket, buffer, sizeof buffer, &endpoint) ==
               cases[i].recv_rc);
        assert(spxudp_recvfrom(&socket, buffer, sizeof buffer, &endpoint) ==
               SPXN_EPOLLIN);
    }

    expect(ROM_CLOSE, 0u, 0u, 0u);
    spxudp_close(&socket);
    assert(fake_rom_drained());
}

static void test_udp_rejects_unsupported_cart(void)
{
    struct spxudp_socket socket;
    struct rom_step step = {0};

    fake_rom_reset(0);
    assert(spxudp_open(&socket) == SPXN_ENOTSUP);
    assert(fake_rom_drained());

    fake_rom_reset(1);
    step.addr = ROM_SOCKET;
    step.carry = 1u;
    step.out_a = 0xF4u;
    fake_rom_expect(step);
    assert(spxudp_open(&socket) == SPXN_EROM);
    assert(spxn_rom_error() == 0xF4u);
    assert(fake_rom_drained());
}

static void test_udp_pointer_and_count_guards(void)
{
    struct spxudp_socket socket;
    struct spxudp_endpoint endpoint = { { 192u, 0u, 2u, 1u }, 123u, 0u };
    uint8_t buffer[2];
    struct rom_step step = {0};

    assert(spxudp_open(0) == SPXN_EINVAL);
    assert(spxudp_poll(0) == SPXN_EINVAL);
    spxudp_close(0);
    assert(spxudp_sendto(0, buffer, 1u, &endpoint) == SPXN_EINVAL);
    assert(spxudp_recvfrom(0, buffer, 1u, &endpoint) == SPXN_EINVAL);

    fake_rom_reset(1);
    step.addr = ROM_SOCKET;
    step.out_a = 0x32u;
    fake_rom_expect(step);
    step = (struct rom_step){0};
    step.addr = ROM_SENDTO;
    step.out_bc = 2u;
    fake_rom_expect(step);
    assert(spxudp_open(&socket) == SPXN_OK);
    assert(spxudp_sendto(&socket, buffer, 1u, &endpoint) == SPXN_EPROTO);
    assert(fake_rom_drained());

    fake_rom_reset(1);
    step = (struct rom_step){0};
    step.addr = ROM_SOCKET;
    step.out_a = 0x33u;
    fake_rom_expect(step);
    step = (struct rom_step){0};
    step.addr = ROM_POLLFD;
    step.out_bc = SPXN_POLLIN;
    fake_rom_expect(step);
    step = (struct rom_step){0};
    step.addr = ROM_RECVFROM;
    step.out_bc = 2u;
    fake_rom_expect(step);
    assert(spxudp_open(&socket) == SPXN_OK);
    assert(spxudp_poll(&socket) == SPXN_POLLIN);
    assert(spxudp_recvfrom(&socket, buffer, 1u, &endpoint) == SPXN_EPROTO);
    assert(fake_rom_drained());

    /* A zero-size recvfrom never reaches the ROM and keeps the grant. */
    fake_rom_reset(1);
    step = (struct rom_step){0};
    step.addr = ROM_SOCKET;
    step.out_a = 0x34u;
    fake_rom_expect(step);
    step = (struct rom_step){0};
    step.addr = ROM_POLLFD;
    step.out_bc = SPXN_POLLIN;
    fake_rom_expect(step);
    step = (struct rom_step){0};
    step.addr = ROM_RECVFROM;
    step.out_bc = 1u;
    fake_rom_expect(step);
    assert(spxudp_open(&socket) == SPXN_OK);
    assert(spxudp_poll(&socket) == SPXN_POLLIN);
    assert(spxudp_recvfrom(&socket, buffer, 0u, &endpoint) == 0);
    assert(spxudp_recvfrom(&socket, buffer, 1u, &endpoint) == 1);
    assert(fake_rom_drained());
}

int main(void)
{
    test_udp_register_contract();
    test_poll_replaces_receive_grant();
    test_udp_rejects_unsupported_cart();
    test_udp_pointer_and_count_guards();
    puts("all UDP driver rules hold");
    return 0;
}
