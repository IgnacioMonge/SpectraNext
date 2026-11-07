#include <assert.h>
#include <stdint.h>
#include <stdio.h>

#include "../spxtls.h"
#include "../spxssh.h"
#include "fake_rom.h"

static const uint8_t ip[4] = { 93u, 184u, 216u, 34u };

static void expect(uint16_t addr, uint8_t carry, uint8_t out_a,
                   uint16_t out_bc)
{
    struct rom_step step = { 0 };
    step.addr = addr;
    step.carry = carry;
    step.out_a = out_a;
    step.out_bc = out_bc;
    fake_rom_expect(step);
}

static void driver_reset(int16_t detect)
{
    int i;

    fake_rom_reset(detect);
    for (i = 0; i < 2; ++i) expect(ROM_CLOSE, 0u, 0u, 0u);
    spxn_close();
    fake_rom_reset(detect);
}

static void expect_resolve(const char *hostname)
{
    struct rom_step step = { 0 };

    step.addr = ROM_GETHOSTBYNAME;
    step.check_hl = 1u;
    step.want_hl = (uint16_t)(uintptr_t)hostname;
    fake_rom_expect(step);
}

static void test_tls_sequence(void)
{
    static const char host[] = "example.com";
    struct rom_step step = { 0 };

    driver_reset(1);
    expect_resolve(host);
    expect(ROM_SOCKET, 0u, 7u, 0u);
    step.addr = ROM_CONNECT;
    step.check_a = 1u;
    step.want_a = 7u;
    step.check_bc = 1u;
    step.want_bc = SPXTLS_PORT;
    fake_rom_expect(step);

    assert(spxtls_connect(host) == SPXN_OK);
    expect(ROM_CLOSE, 0u, 0u, 0u);
    spxn_close();
    assert(fake_rom_drained());
}

static void test_guards(void)
{
    static const char host[] = "example.com";

    driver_reset(1);
    assert(spxtls_connect(0) == SPXN_EINVAL);
    assert(spxtls_connect("") == SPXN_EINVAL);
    assert(fake_rom_position() == 0);

    driver_reset(0);
    assert(spxtls_connect(host) == SPXN_ENOTSUP);
    assert(fake_rom_position() == 0);

    driver_reset(1);
    expect(ROM_SOCKET, 0u, 3u, 0u);
    expect(ROM_CONNECT, 0u, 0u, 0u);
    assert(spxn_connect(ip, 1883u) == SPXN_OK);
    assert(spxtls_connect(host) == SPXN_EBADSTATE);
    expect(ROM_CLOSE, 0u, 0u, 0u);
    spxn_close();
    assert(fake_rom_drained());
}

static void test_failures_rollback(void)
{
    static const char host[] = "example.com";
    struct rom_step step = { 0 };

    driver_reset(1);
    step.addr = ROM_GETHOSTBYNAME;
    step.carry = 1u;
    step.out_a = 0xFAu;
    fake_rom_expect(step);
    assert(spxtls_connect(host) == SPXN_EROM);
    assert(spxn_rom_error() == 0xFAu);
    assert(fake_rom_drained());

    expect_resolve(host);
    expect(ROM_SOCKET, 0u, 9u, 0u);
    step = (struct rom_step){ 0 };
    step.addr = ROM_CONNECT;
    step.carry = 1u;
    step.out_a = 0xFBu;
    step.check_a = 1u;
    step.want_a = 9u;
    step.check_bc = 1u;
    step.want_bc = SPXTLS_PORT;
    fake_rom_expect(step);
    step = (struct rom_step){ 0 };
    step.addr = ROM_CLOSE;
    step.check_a = 1u;
    step.want_a = 9u;
    fake_rom_expect(step);
    assert(spxtls_connect(host) == SPXN_EROM);
    assert(spxn_rom_error() == 0xFBu);
    assert(fake_rom_drained());

    /* Rollback left the shared stream state CLOSED. */
    expect_resolve(host);
    expect(ROM_SOCKET, 0u, 4u, 0u);
    expect(ROM_CONNECT, 0u, 0u, 0u);
    assert(spxtls_connect(host) == SPXN_OK);
    expect(ROM_CLOSE, 0u, 0u, 0u);
    spxn_close();
    assert(fake_rom_drained());
}

/* Any other port selects the backend in SOCKET's DE ($FFF0 TLS, $FFF1 SSH);
   443 and 22 keep the plain socket the controller already offloads. */
static void expect_offload(const char *host, uint16_t selector, uint16_t port)
{
    struct rom_step step = { 0 };

    expect_resolve(host);
    step.addr = ROM_SOCKET;
    step.check_de = 1u;
    step.want_de = selector;
    step.out_a = 5u;
    fake_rom_expect(step);
    step = (struct rom_step){ 0 };
    step.addr = ROM_CONNECT;
    step.check_bc = 1u;
    step.want_bc = port;
    fake_rom_expect(step);
}

static void test_selected_ports(void)
{
    static const char host[] = "mqtt.example.com";
    static const char login[] = "user@shell.example.com";

    driver_reset(1);
    expect_offload(host, 0xFFF0u, 8883u);
    assert(spxtls_connect_port(host, 8883u) == SPXN_OK);
    expect(ROM_CLOSE, 0u, 0u, 0u);
    spxn_close();

    expect_offload(host, 0u, 443u);
    assert(spxtls_connect_port(host, 443u) == SPXN_OK);
    expect(ROM_CLOSE, 0u, 0u, 0u);
    spxn_close();

    expect_offload(login, 0xFFF1u, 2220u);
    assert(spxssh_connect(login, 2220u) == SPXN_OK);
    expect(ROM_CLOSE, 0u, 0u, 0u);
    spxn_close();

    expect_offload(login, 0u, 22u);
    assert(spxssh_connect(login, 22u) == SPXN_OK);
    expect(ROM_CLOSE, 0u, 0u, 0u);
    spxn_close();

    assert(spxtls_connect_port(host, 0u) == SPXN_EINVAL);
    assert(spxssh_connect("", 22u) == SPXN_EINVAL);
    assert(fake_rom_drained());
}

int main(void)
{
    test_tls_sequence();
    test_selected_ports();
    test_guards();
    test_failures_rollback();
    puts("all TLS offload rules hold");
    return 0;
}
