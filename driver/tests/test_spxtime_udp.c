/* Composition test: real resolver + UDP + SNTP over the scripted ROM.
 *
 * Parser success has its own focused suite. This test crosses the real module
 * seams and proves that a 2048-byte caller scratch is clamped to the ROM's
 * 2047-byte RECVFROM limit, then closed on the receive error path.
 */

#include "../spxtime.h"
#include "../spxn_rom.h"
#include "fake_rom.h"

#include <assert.h>
#include <stdio.h>

void spxtime_idle(void)
{
}

static struct rom_step step(uint16_t addr)
{
    struct rom_step s = {0};
    s.addr = addr;
    return s;
}

int main(void)
{
    uint8_t scratch[2048];
    struct spxtime_result out;
    struct spxtime_request request = {
        "clock.test", scratch, sizeof scratch, 1u, &out
    };
    struct rom_step s;

    fake_rom_reset(1);

    fake_rom_expect(step(ROM_GETHOSTBYNAME));

    s = step(ROM_SOCKET);
    s.check_bc = 1u;
    s.want_bc = SOCK_DGRAM;
    s.out_a = 7u;
    fake_rom_expect(s);

    s = step(ROM_SENDTO);
    s.check_a = 1u;
    s.want_a = 7u;
    s.check_bc = 1u;
    s.want_bc = SPXTIME_SNTP_PACKET_SIZE;
    s.out_bc = SPXTIME_SNTP_PACKET_SIZE;
    fake_rom_expect(s);

    s = step(ROM_POLLFD);
    s.check_a = 1u;
    s.want_a = 7u;
    s.out_bc = SPXN_POLLIN;
    fake_rom_expect(s);

    s = step(ROM_RECVFROM);
    s.check_a = 1u;
    s.want_a = 7u;
    s.check_bc = 1u;
    s.want_bc = 2047u;
    s.carry = 1u;
    s.out_a = 0xF4u;
    fake_rom_expect(s);

    s = step(ROM_CLOSE);
    s.check_a = 1u;
    s.want_a = 7u;
    fake_rom_expect(s);

    assert(spxtime_sntp(&request) == SPXN_EROM);
    assert(spxn_rom_error() == 0xF4u);
    assert(scratch[0] == 0x23u);
    assert(fake_rom_drained());
    puts("SNTP/UDP/ROM composition holds");
    return 0;
}
