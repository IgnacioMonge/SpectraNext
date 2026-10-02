#include <assert.h>
#include <string.h>
#include "../icmp_proof/icmp_packet.h"

static void checksum_at(uint8_t *packet, uint16_t length, uint8_t offset)
{
    uint16_t checksum;
    packet[offset] = packet[offset + 1] = 0;
    checksum = icmp_checksum(packet, length);
    packet[offset] = (uint8_t)(checksum >> 8);
    packet[offset + 1] = (uint8_t)checksum;
}

int main(void)
{
    static const uint8_t expected[ICMP_ECHO_SIZE] = {
        8, 0, 0x45, 0x45, 0x12, 0x34, 0x56, 0x78,
        'S', 'P', 'X', '-', 'P', 'I', 'N', 'G'
    };
    static const uint8_t ipv4[20] = {
        0x45, 0, 0, 36, 0x12, 0x34, 0x40, 0, 64, 1, 0x3c, 0x6e,
        192, 0, 2, 1, 198, 51, 100, 2
    };
    static const uint8_t peer[4] = { 192, 0, 2, 1 };
    static const uint8_t local[4] = { 198, 51, 100, 2 };
    static const uint8_t changed_header[] = { 0, 2, 3, 6, 7, 9, 12, 16 };
    static const uint8_t odd_bytes[3] = { 0x12, 0x34, 0x56 };
    uint8_t request[ICMP_ECHO_SIZE], reply[ICMP_ECHO_SIZE], packet[80];
    unsigned i;

    icmp_echo_make(request, 0x1234, 0x5678);
    assert(memcmp(request, expected, sizeof request) == 0);
    assert(icmp_checksum(odd_bytes, sizeof odd_bytes) == 0x97cb);
    assert(!icmp_echo_reply(request, sizeof request, request, peer, local));
    memcpy(reply, request, sizeof reply);
    reply[0] = 0;
    reply[2] = 0x4d;
    assert(icmp_echo_reply(reply, sizeof reply, request, peer, local));
    assert(icmp_echo_reply(reply, sizeof reply, request, 0, 0));
    for (i = 0; i < sizeof reply; ++i) {
        memcpy(packet, reply, sizeof reply);
        packet[i] ^= 1;
        assert(!icmp_echo_reply(packet, sizeof reply, request, peer, local));
        if (i != 2 && i != 3) {
            checksum_at(packet, sizeof reply, 2);
            assert(!icmp_echo_reply(packet, sizeof reply, request, peer, local));
        }
    }
    for (i = 0; i < 36; ++i)
        if (i != sizeof reply)
            assert(!icmp_echo_reply(reply, (uint16_t)i, request, peer, local));

    memcpy(packet, ipv4, sizeof ipv4);
    memcpy(packet + sizeof ipv4, reply, sizeof reply);
    assert(icmp_echo_reply(packet, 36, request, peer, local));
    assert(!icmp_echo_reply(packet, 35, request, peer, local));
    assert(!icmp_echo_reply(packet, 37, request, peer, local));
    assert(!icmp_echo_reply(packet, 36, request, local, peer));
    assert(!icmp_echo_reply(packet, 36, request, 0, local));
    for (i = 0; i < sizeof changed_header; ++i) {
        uint8_t offset = changed_header[i];
        memcpy(packet, ipv4, sizeof ipv4);
        packet[offset] ^= offset == 6 ? 0x20 : 1;
        checksum_at(packet, sizeof ipv4, 10);
        assert(!icmp_echo_reply(packet, 36, request, peer, local));
    }
    memcpy(packet, ipv4, sizeof ipv4);
    packet[10] ^= 1;
    assert(!icmp_echo_reply(packet, 36, request, peer, local));
    memcpy(packet, ipv4, sizeof ipv4);
    packet[6] = 0x80;
    checksum_at(packet, sizeof ipv4, 10);
    assert(!icmp_echo_reply(packet, 36, request, peer, local));

    /* Options change the header size; the payload still has to fit exactly. */
    memcpy(packet, ipv4, sizeof ipv4);
    packet[0] = 0x46;
    packet[3] = 40;
    memset(packet + 20, 1, 4);
    memcpy(packet + 24, reply, sizeof reply);
    checksum_at(packet, 24, 10);
    assert(icmp_echo_reply(packet, 40, request, peer, local));
    packet[0] = 0x44;
    checksum_at(packet, 20, 10);
    assert(!icmp_echo_reply(packet, 40, request, peer, local));
    packet[0] = 0x4f;
    assert(!icmp_echo_reply(packet, 40, request, peer, local));
    assert(!icmp_echo_reply(0, 16, request, peer, local));
    assert(!icmp_echo_reply(reply, 16, 0, peer, local));
    return 0;
}
