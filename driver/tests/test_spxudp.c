#include "../spxudp.h"
#include "fake_rom.h"

#include <assert.h>
#include <stdio.h>

static void test_udp_register_contract_and_poll_gate(void)
{
    struct spxudp_socket socket;
    struct spxudp_endpoint endpoint = { { 192u, 0u, 2u, 1u }, 123u, 0u };
    uint8_t buffer[64];
    struct rom_step step = {0};

    fake_rom_reset(1);

    step.addr = ROM_SOCKET;
    step.check_bc = 1u;
    step.want_bc = SOCK_DGRAM;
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

    step = (struct rom_step){0};
    step.addr = ROM_POLLFD;
    step.check_a = 1u;
    step.want_a = 0x31u;
    step.zero = 1u;
    fake_rom_expect(step);

    step = (struct rom_step){0};
    step.addr = ROM_POLLFD;
    step.check_a = 1u;
    step.want_a = 0x31u;
    step.out_bc = SPXN_POLLIN;
    fake_rom_expect(step);

    step = (struct rom_step){0};
    step.addr = ROM_POLLFD;
    step.check_a = 1u;
    step.want_a = 0x31u;
    step.zero = 1u;
    fake_rom_expect(step);

    step = (struct rom_step){0};
    step.addr = ROM_POLLFD;
    step.check_a = 1u;
    step.want_a = 0x31u;
    step.out_bc = SPXN_POLLIN;
    fake_rom_expect(step);

    step = (struct rom_step){0};
    step.addr = ROM_POLLFD;
    step.check_a = 1u;
    step.want_a = 0x31u;
    step.carry = 1u;
    step.out_a = 0xFFu;
    fake_rom_expect(step);

    step = (struct rom_step){0};
    step.addr = ROM_POLLFD;
    step.check_a = 1u;
    step.want_a = 0x31u;
    step.out_bc = SPXN_POLLIN;
    fake_rom_expect(step);

    step = (struct rom_step){0};
    step.addr = ROM_POLLFD;
    step.check_a = 1u;
    step.want_a = 0x31u;
    step.out_bc = SPXN_POLLHUP;
    fake_rom_expect(step);

    step = (struct rom_step){0};
    step.addr = ROM_POLLFD;
    step.check_a = 1u;
    step.want_a = 0x31u;
    step.out_bc = SPXN_POLLIN;
    fake_rom_expect(step);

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
    assert(spxudp_recvfrom(&socket, buffer, sizeof buffer, &endpoint) ==
           SPXN_EPOLLIN);
    assert(spxudp_poll(&socket) == 0);
    assert(spxudp_poll(&socket) == SPXN_POLLIN);
    assert(spxudp_poll(&socket) == 0);
    assert(spxudp_recvfrom(&socket, buffer, sizeof buffer, &endpoint) ==
           SPXN_EPOLLIN);
    assert(spxudp_poll(&socket) == SPXN_POLLIN);
    assert(spxudp_poll(&socket) == SPXN_EROM);
    assert(spxudp_recvfrom(&socket, buffer, sizeof buffer, &endpoint) ==
           SPXN_EPOLLIN);
    assert(spxudp_poll(&socket) == SPXN_POLLIN);
    assert(spxudp_poll(&socket) == SPXN_POLLHUP);
    assert(spxudp_recvfrom(&socket, buffer, sizeof buffer, &endpoint) ==
           SPXN_EPOLLIN);
    assert(spxudp_poll(&socket) == SPXN_POLLIN);
    assert(spxudp_recvfrom(&socket, buffer, sizeof buffer, &endpoint) == 48);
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
}

int main(void)
{
    test_udp_register_contract_and_poll_gate();
    test_udp_rejects_unsupported_cart();
    test_udp_pointer_and_count_guards();
    puts("all UDP driver rules hold");
    return 0;
}
