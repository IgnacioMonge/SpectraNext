/* Scripted ROM checks for the experimental physical ICMP probe. */
#include <assert.h>
#include <stdio.h>
#include <string.h>

static int probe_printf(const char *format, ...);
#define printf probe_printf
#define main icmp_probe_main
#include "../icmp_proof/main.c"
#undef main
#undef printf

struct spxn_regs spxn_regs;
struct step {
    uint16_t addr, bc, repeat;
    uint8_t flags, a;
};
static struct step steps[8];
static unsigned planned, consumed, detects, snapshots, opens, owned, closes;
static unsigned sends, waits;
static int16_t detection;
static uint16_t tick;
static uint8_t modes[2][12], readable, rx_variant;
static char marker[512];
static size_t marker_len;

static int probe_printf(const char *format, ...)
{
    (void)format;
    return 0;
}

void con_putc(uint8_t c)
{
    assert(marker_len + 1 < sizeof marker);
    marker[marker_len++] = (char)c;
    marker[marker_len] = '\0';
}

static void expect(uint16_t addr, uint8_t flags, uint8_t a, uint16_t bc)
{
    assert(planned < sizeof steps / sizeof steps[0]);
    steps[planned++] = (struct step){ addr, bc, 1, flags, a };
}

static struct step next(uint16_t addr)
{
    struct step step;
    assert(detects == 1 && consumed < planned);
    step = steps[consumed];
    assert(step.addr == addr);
    if (--steps[consumed].repeat == 0) ++consumed;
    return step;
}

int16_t spxn_rom_detect(void)
{
    assert(detects++ == 0 && consumed == 0);
    return detection;
}

void icmp_snapshot(uint8_t *out)
{
    assert(snapshots < 2);
    assert(out == (snapshots == 0 ? before : after));
    assert(snapshots == 0 ? opens == 0 : owned == 1);
    memcpy(out, modes[snapshots++], sizeof before);
}

uint16_t icmp_ticks(void) { return tick; }

void icmp_wait(void)
{
    assert(++waits <= 250);
    ++tick;
}

uint8_t spxn_rom_ixcall(uint16_t addr)
{
    struct step step = next(addr);
    assert(addr == ROM_SPECTRANEXT || addr == ROM_SENDTO);
    if (addr == ROM_SPECTRANEXT) {
        assert(spxn_regs.a == 0);
        assert(spxn_regs.de == (uint16_t)(uintptr_t)local_ip);
        /* Host pointers cannot round-trip through the Z80's DE register. */
        memcpy(local_ip, "\xC0\x00\x02\x65", sizeof local_ip);
    } else {
        assert(owned == 1 && snapshots == 2 && sends++ == 0);
        assert(spxn_regs.a == 0xd7 && spxn_regs.bc == ICMP_ECHO_SIZE);
        assert(spxn_regs.de == (uint16_t)(uintptr_t)request);
        assert(spxn_regs.hl == (uint16_t)(uintptr_t)endpoint);
        assert(icmp_checksum(request, sizeof request) == 0);
        assert(icmp_word(request + 4) == tick && icmp_word(request + 6) == 1);
        assert(memcmp(endpoint, "\xC0\x00\x02\x01\0\0\0\0", 8) == 0);
    }
    spxn_regs.a = step.a;
    spxn_regs.bc = step.bc;
    return step.flags;
}

uint8_t spxn_rom_hlcall(uint16_t addr)
{
    struct step step = next(addr);
    if (addr == ROM_SOCKET) {
        assert(snapshots == 1 && opens++ == 0);
        assert(spxn_regs.a == 0 && spxn_regs.bc == 3 && spxn_regs.de == 1);
        owned = !(step.flags & ROM_CARRY);
    } else {
        assert(owned == 1 && closes == 0 && spxn_regs.a == 0xd7);
        if (addr == ROM_POLLFD) {
            assert(sends == 1);
            readable = !(step.flags & (ROM_ZERO | ROM_CARRY)) &&
                       (step.bc & SPXN_POLLIN) &&
                       !(step.bc & (SPXN_POLLHUP | SPXN_POLLNVAL));
        } else if (addr == ROM_RECV) {
            uint8_t *echo_packet = received + (rx_variant == 2 ? 0 : 6);
            uint16_t checksum;
            assert(readable && spxn_regs.bc == sizeof received);
            assert(spxn_regs.de == (uint16_t)(uintptr_t)received);
            readable = 0;
            memset(received, 0, sizeof received);
            memcpy(received, endpoint, 4);
            received[5] = ICMP_ECHO_SIZE;
            memcpy(echo_packet, request, ICMP_ECHO_SIZE);
            echo_packet[0] = rx_variant == 5 ? 8 : 0;
            echo_packet[2] = echo_packet[3] = 0;
            checksum = icmp_checksum(echo_packet, ICMP_ECHO_SIZE);
            echo_packet[2] = (uint8_t)(checksum >> 8);
            echo_packet[3] = (uint8_t)checksum;
            if (rx_variant == 1) received[3] ^= 1;
            if (rx_variant == 3) received[5] ^= 1;
            if (rx_variant == 4) echo_packet[8] ^= 1;
        } else {
            const char *closing = "CLOSE RAW...\n";
            assert(addr == ROM_CLOSE && closes++ == 0);
            assert(marker_len >= strlen(closing));
            assert(strcmp(marker + marker_len - strlen(closing), closing) == 0);
            assert(strstr(marker, "ICMPPROBE DONE") == NULL);
        }
    }
    spxn_regs.a = step.a;
    spxn_regs.bc = step.bc;
    return step.flags;
}

static void reset(int16_t detected)
{
    detection = detected;
    planned = consumed = detects = snapshots = opens = owned = closes = 0;
    sends = waits = marker_len = 0;
    tick = 0x1234;
    readable = rx_variant = 0;
    marker[0] = '\0';
    memset(&spxn_regs, 0, sizeof spxn_regs);
    memset(modes, 0, sizeof modes);
    modes[1][0] = 3;
    modes[1][1] = 0x32;
    modes[1][2] = 1;
}

static void online(void)
{
    reset(1);
    expect(ROM_SPECTRANEXT, 0, 0, 0x0203);
    expect(ROM_SOCKET, 0, 0xd7, 0);
}

static void finish(uint8_t flags)
{
    expect(ROM_CLOSE, flags, 0xe3, 0);
}

static void run(int result, int verified)
{
    assert(icmp_probe_main() == result);
    assert(detects == 1 && consumed == planned && closes == owned);
    assert(snapshots == (owned ? 2 : opens ? 1 : 0));
    assert((strstr(marker, "ICMP ECHO VERIFIED\n") != NULL) == verified);
    assert((strstr(marker, "ICMPPROBE DONE\n") != NULL) == (int)owned);
}

int main(void)
{
    int detected;
    unsigned i;
    for (detected = -1; detected <= 2; ++detected) {
        if (detected == 1) continue;
        reset((int16_t)detected);
        run(1, 0);
    }
    reset(1);
    expect(ROM_SPECTRANEXT, ROM_CARRY, 0xe1, 0x0203);
    run(1, 0);
    for (i = 0; i < 2; ++i) {
        reset(1);
        expect(ROM_SPECTRANEXT, 0, 0, i ? 0x0202 : 0x0103);
        run(1, 0);
    }
    reset(1);
    expect(ROM_SPECTRANEXT, 0, 0, 0x0203);
    expect(ROM_SOCKET, ROM_CARRY, 0xe2, 0);
    run(1, 0);

    for (i = 0; i < 6; ++i) {
        online();
        if (i == 0) memset(modes[1], 0, sizeof modes[1]);
        if (i == 1) modes[1][1] = 0x13;
        if (i == 2) modes[1][2] = 0;
        if (i == 3) modes[1][3] = 1;
        if (i == 4) modes[0][1] = 0x13;
        if (i == 5) modes[1][0] = 1;
        finish(0);
        run(0, 0);
    }
    for (i = 0; i < 4; ++i) {
        online();
        memset(modes[1], 0, sizeof modes[1]);
        modes[1][i * 3] = 3;
        modes[1][i * 3 + 1] = 0x32;
        modes[1][i * 3 + 2] = 1;
        expect(ROM_SENDTO, ROM_CARRY, 0xe3, ICMP_ECHO_SIZE);
        finish(0);
        run(0, 0);
    }
    online();
    expect(ROM_SENDTO, 0, 0, ICMP_ECHO_SIZE - 1);
    finish(0);
    run(0, 0);
    for (i = 0; i < 3; ++i) {
        online();
        expect(ROM_SENDTO, 0, 0, ICMP_ECHO_SIZE);
        expect(ROM_POLLFD, i == 0 ? ROM_CARRY : 0, 0xe3,
               i == 1 ? SPXN_POLLHUP | SPXN_POLLIN : SPXN_POLLNVAL);
        finish(0);
        run(0, 0);
    }
    for (i = 0; i < 2; ++i) {
        online();
        tick = i ? 0xfffa : 0x1234;
        expect(ROM_SENDTO, 0, 0, ICMP_ECHO_SIZE);
        expect(ROM_POLLFD, i ? ROM_ZERO : 0, 0, i ? SPXN_POLLIN : 0);
        steps[planned - 1].repeat = 250;
        finish(0);
        run(0, 0);
        assert(waits == 250 && tick == (i ? 244 : 0x132e));
    }
    for (i = 0; i < 9; ++i) {
        online();
        rx_variant = (uint8_t)i;
        expect(ROM_SENDTO, 0, 0, ICMP_ECHO_SIZE);
        expect(ROM_POLLFD, 0, 0, SPXN_POLLIN);
        expect(ROM_RECV, i == 6 ? ROM_CARRY : 0, 0xe3,
               i == 2 ? ICMP_ECHO_SIZE : i == 7 ? 513 : 6 + ICMP_ECHO_SIZE);
        finish(i == 8 ? ROM_CARRY : 0);
        run(i == 8 ? 1 : 0, i == 0 || i == 8);
    }
    puts("icmp proof host gates hold");
    return 0;
}
