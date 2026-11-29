/* Real native state machine, modeled ROM; extra pointer arguments translate
   the 16-bit ROM address space without truncating host pointers. The model
   still checks every pointer encoded into the production register block. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../spxicmp.h"
#include "../spxinfo.h"
#include "../spxudp.h"
#include "../spxn_rom.h"

uint8_t spxinfo_has_beta2(void);
static uint8_t native_hlcall(uint16_t addr, uint8_t *local, uint8_t *packet,
                             struct spxudp_endpoint *endpoint);
static uint8_t native_ixcall(uint16_t addr, uint8_t *local, uint8_t *packet,
                             struct spxudp_endpoint *endpoint);
#define spxn_rom_hlcall(addr) native_hlcall((addr), local, packet, &endpoint)
#define spxn_rom_ixcall(addr) native_ixcall((addr), local, packet, &endpoint)
#include "../spxicmp.c"
#undef spxn_rom_hlcall
#undef spxn_rom_ixcall

struct spxn_regs spxn_regs;
static const uint8_t peer[4] = {192, 0, 2, 1}, own_ip[4] = {198, 51, 100, 2};
static uint8_t scratch[2048], sent[ICMP_ECHO_SIZE];
static struct spxicmp_result out;
static struct spxicmp_request req;
static uint16_t frames, fail_at, send_count, receive_count, poll_flags;
static unsigned calls, opens, sends, polls, reads, closes, waits;
static int16_t detection;
static uint8_t supported, diagnostic, close_error, fd, poll_zero;
static uint16_t send_delay, read_delay;
enum traffic { BARE, IPV4, OPTIONS, WRONG_PEER, NO_PEER, WRONG_INNER_PEER,
               WRONG_LOCAL, BAD_ID, BAD_SEQ, BAD_PAYLOAD, BAD_CHECKSUM,
               SHORT, BAD_IP_CHECKSUM, BAD_IP_FRAGMENT, ECHO_REQUEST,
               UNRELATED_THEN_REPLY, EMPTY };
static enum traffic traffic;

int16_t spxn_rom_detect(void) { return detection; }
uint8_t spxinfo_has_beta2(void) { return detection == 1 && supported; }
uint8_t spxn_rom_error(void) { return diagnostic; }
void spxn_rom_error_set(uint8_t value) { diagnostic = value; }
uint16_t spxicmp_ticks(void) { return frames; }
void spxicmp_idle(void) { ++frames; assert(++waits < 32); }

static uint8_t failure(uint16_t addr)
{
    ++calls;
    if (addr != fail_at && !(addr == ROM_CLOSE && close_error)) return 0;
    diagnostic = addr == ROM_CLOSE ? 0xe2 : 0xe1;
    return ROM_CARRY;
}

static uint8_t native_hlcall(uint16_t addr, uint8_t *local, uint8_t *packet,
                             struct spxudp_endpoint *endpoint)
{
    uint8_t failed;
    (void)packet; (void)endpoint;
    assert(supported && detection == 1);
    failed = failure(addr);
    if (addr == SPXICMP_GET_INET) {
        assert(!opens && !sends && !closes);
        assert(spxn_regs.de == (uint16_t)(uintptr_t)local);
        memcpy(local, own_ip, 4);
    } else if (addr == ROM_SOCKET) {
        assert(opens++ == 0 && !sends && !closes);
        assert(spxn_regs.bc == 3 && spxn_regs.de == 1);
        spxn_regs.a = fd;
    } else if (addr == ROM_POLLFD) {
        assert(sends == 1 && !closes && spxn_regs.a == fd);
        ++polls;
        spxn_regs.bc = poll_flags;
        if (poll_zero || traffic == EMPTY) return failed | ROM_ZERO;
    } else {
        assert(addr == ROM_CLOSE && opens == 1 && closes++ == 0);
        assert(spxn_regs.a == fd);
    }
    return failed;
}

static void checksum_at(uint8_t *packet, uint16_t length, uint8_t offset)
{
    uint16_t checksum;
    packet[offset] = packet[offset + 1] = 0;
    checksum = icmp_checksum(packet, length);
    packet[offset] = (uint8_t)(checksum >> 8);
    packet[offset + 1] = (uint8_t)checksum;
}

static uint8_t native_ixcall(uint16_t addr, uint8_t *local, uint8_t *packet,
                             struct spxudp_endpoint *endpoint)
{
    uint8_t failed = failure(addr), header = 0, *reply;
    assert(!memcmp(local, own_ip, 4));
    assert(opens == 1 && !closes && spxn_regs.a == fd);
    assert(spxn_regs.hl == (uint16_t)(uintptr_t)endpoint);
    assert(!endpoint->port && !endpoint->local_port);
    if (addr == ROM_SENDTO) {
        assert(sends++ == 0 && !polls && !reads);
        assert(spxn_regs.de == (uint16_t)(uintptr_t)packet);
        assert(spxn_regs.bc == ICMP_ECHO_SIZE);
        assert(!memcmp(endpoint->ip4be, peer, 4));
        assert(packet[0] == 8 && packet[1] == 0);
        assert(icmp_checksum(packet, ICMP_ECHO_SIZE) == 0);
        assert(icmp_word(packet + 4) == req.identifier);
        assert(icmp_word(packet + 6) == req.sequence);
        assert(!memcmp(packet + 8, "SPX-PING", 8));
        memcpy(sent, packet, sizeof sent);
        spxn_regs.bc = send_count;
        frames = (uint16_t)(frames + send_delay);
        return failed;
    }
    assert(addr == ROM_RECVFROM && polls > reads && sends == 1);
    ++reads;
    assert(spxn_regs.de == (uint16_t)(uintptr_t)scratch);
    assert(spxn_regs.bc == (req.scratch_size < 2048 ? req.scratch_size : 2047));
    assert(!endpoint->ip4be[0] && !endpoint->ip4be[1] &&
           !endpoint->ip4be[2] && !endpoint->ip4be[3]);
    if (traffic != NO_PEER) memcpy(endpoint->ip4be, peer, 4);
    if (traffic == WRONG_PEER || (traffic == UNRELATED_THEN_REPLY && reads == 1))
        endpoint->ip4be[3] ^= 1;
    if (traffic == IPV4 || traffic == WRONG_INNER_PEER ||
        traffic == WRONG_LOCAL || traffic == BAD_IP_CHECKSUM ||
        traffic == BAD_IP_FRAGMENT) header = 20;
    if (traffic == OPTIONS) header = 24;
    memset(scratch, 0, req.scratch_size < 2048 ? req.scratch_size : 2047);
    reply = scratch + header;
    memcpy(reply, sent, ICMP_ECHO_SIZE);
    reply[0] = 0;
    if (traffic == BAD_ID) reply[4] ^= 1;
    if (traffic == BAD_SEQ) reply[7] ^= 1;
    if (traffic == BAD_PAYLOAD) reply[9] ^= 1;
    if (traffic == ECHO_REQUEST) reply[0] = 8;
    checksum_at(reply, ICMP_ECHO_SIZE, 2);
    if (traffic == BAD_CHECKSUM) reply[2] ^= 1;
    if (header) {
        scratch[0] = (uint8_t)(0x40 | (header / 4));
        scratch[3] = header + ICMP_ECHO_SIZE;
        scratch[8] = 64; scratch[9] = 1;
        memcpy(scratch + 12, peer, 4);
        memcpy(scratch + 16, own_ip, 4);
        if (traffic == WRONG_INNER_PEER) scratch[15] ^= 1;
        if (traffic == WRONG_LOCAL) scratch[19] ^= 1;
        if (traffic == BAD_IP_FRAGMENT) scratch[6] = 0x20;
        checksum_at(scratch, header, 10);
        if (traffic == BAD_IP_CHECKSUM) scratch[10] ^= 1;
    }
    spxn_regs.bc = receive_count ? receive_count :
        (uint16_t)(header + ICMP_ECHO_SIZE - (traffic == SHORT));
    frames = (uint16_t)(frames + read_delay);
    return failed;
}

static void reset(void)
{
    detection = supported = 1;
    frames = 0xfffe;
    calls = opens = sends = polls = reads = closes = waits = 0;
    fail_at = receive_count = diagnostic = close_error = poll_zero = 0;
    send_delay = read_delay = 0;
    send_count = ICMP_ECHO_SIZE; poll_flags = SPXN_POLLIN; fd = 0xd7;
    traffic = BARE;
    req.ip4be = peer; req.scratch = scratch; req.scratch_size = sizeof scratch;
    req.identifier = 0x1234; req.sequence = 0x5678; req.timeout_ticks = 4;
    req.out = &out;
    memset(&out, 0x55, sizeof out);
    memset(scratch, 0x55, sizeof scratch);
}

static void check(int16_t expected)
{
    assert(spxicmp_ping(&req) == expected);
    assert(closes == (opens && fail_at != ROM_SOCKET ? 1u : 0u));
    assert(scratch[2047] == 0x55);
    if (expected == SPXN_OK) assert(out.received_bytes >= ICMP_ECHO_SIZE);
    else if (!close_error && fail_at != ROM_CLOSE) assert(out.received_bytes == 0);
}

int main(void)
{
    enum traffic t;
    unsigned i;
    const uint16_t failures[] = {SPXICMP_GET_INET, ROM_SOCKET, ROM_SENDTO,
                                ROM_POLLFD, ROM_RECVFROM, ROM_CLOSE};
    reset(); assert(spxicmp_ping(NULL) == SPXN_EINVAL); assert(!calls);
    for (i = 0; i < 7; ++i) {
        reset();
        switch (i) {
        case 0: req.ip4be = NULL; break;
        case 1: req.scratch = NULL; break;
        case 2: req.out = NULL; break;
        case 3: req.scratch_size = SPXICMP_SCRATCH_SIZE - 1; break;
        case 4: req.timeout_ticks = 0; break;
        case 5: req.timeout_ticks = 32768u; break;
        case 6: { static uint8_t multicast[4] = {224, 0, 0, 1}; req.ip4be = multicast; }
        }
        assert(spxicmp_ping(&req) == SPXN_EINVAL && !calls);
    }
    reset(); detection = 0; check(SPXN_ENOTSUP); assert(!calls);
    reset(); supported = 0; check(SPXN_ENOTSUP); assert(!calls);
    for (i = 0; i < sizeof failures / sizeof failures[0]; ++i) {
        reset(); fail_at = failures[i]; check(SPXN_EROM);
        assert(diagnostic == (fail_at == ROM_CLOSE ? 0xe2 : 0xe1));
    }
    reset(); fail_at = ROM_RECVFROM; close_error = 1; check(SPXN_EROM);
    assert(diagnostic == 0xe1);
    reset(); send_count = 0; check(SPXN_EPROTO); assert(!polls);
    reset(); send_count = ICMP_ECHO_SIZE - 1; check(SPXN_EPROTO);
    reset(); send_count = ICMP_ECHO_SIZE + 1; check(SPXN_EPROTO);
    reset(); receive_count = 2048; check(SPXN_EPROTO);
    reset(); req.scratch_size = SPXICMP_SCRATCH_SIZE; check(SPXN_OK);
    reset(); req.scratch_size = SPXICMP_SCRATCH_SIZE;
    receive_count = SPXICMP_SCRATCH_SIZE + 1; check(SPXN_EPROTO);
    reset(); poll_flags = SPXN_POLLIN | SPXN_POLLNVAL; check(SPXN_EROM); assert(!reads);
    reset(); poll_flags = SPXN_POLLIN | SPXN_POLLHUP; check(SPXN_EROM); assert(!reads);
    reset(); poll_zero = 1; check(SPXICMP_ETIMEOUT); assert(!reads && waits == 4);
    reset(); poll_flags = 0; check(SPXICMP_ETIMEOUT); assert(!reads && waits == 4);
    reset(); close_error = 1; check(SPXN_EROM); assert(diagnostic == 0xe2);
    for (t = BARE; t <= EMPTY; ++t) {
        reset(); traffic = t;
        check(t <= OPTIONS || t == UNRELATED_THEN_REPLY ? SPXN_OK : SPXICMP_ETIMEOUT);
        if (t == UNRELATED_THEN_REPLY) {
            assert(reads == 2 && waits == 1 && out.ignored_packets == 1);
            assert(out.elapsed_ticks == 1);
        } else if (t >= WRONG_PEER && t < UNRELATED_THEN_REPLY) {
            assert(out.ignored_packets == 4 && out.elapsed_ticks == 4);
        }
    }
    reset(); send_delay = 4; check(SPXICMP_ETIMEOUT); assert(!polls);
    reset(); read_delay = 4; check(SPXICMP_ETIMEOUT); assert(out.elapsed_ticks == 4);
    reset(); traffic = EMPTY; close_error = 1; diagnostic = 0x91;
    check(SPXICMP_ETIMEOUT); assert(diagnostic == 0x91);
    reset(); fd = 0; check(SPXN_OK);
    puts("Native ICMP: ROM ABI, exact matching, wrap-safe deadline, errors and ownership hold");
    return 0;
}
