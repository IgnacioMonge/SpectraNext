#ifndef ICMP_PACKET_H
#define ICMP_PACKET_H

#include <stdint.h>

#define ICMP_ECHO_SIZE 16

static uint16_t icmp_word(const uint8_t *bytes)
{
    return (uint16_t)(((uint16_t)bytes[0] << 8) | bytes[1]);
}

static uint16_t icmp_checksum(const uint8_t *bytes, uint16_t length)
{
    uint16_t sum = 0, word;
    while (length != 0) {
        word = (uint16_t)((uint16_t)*bytes++ << 8);
        --length;
        if (length != 0) {
            word |= *bytes++;
            --length;
        }
        sum = (uint16_t)(sum + word);
        if (sum < word)
            ++sum;
    }
    return (uint16_t)~sum;
}

static void icmp_echo_make(uint8_t packet[ICMP_ECHO_SIZE],
                           uint16_t id, uint16_t seq)
{
    static const uint8_t payload[8] = { 'S', 'P', 'X', '-', 'P', 'I', 'N', 'G' };
    uint16_t checksum;
    uint8_t i;
    packet[0] = 8;
    packet[1] = packet[2] = packet[3] = 0;
    packet[4] = (uint8_t)(id >> 8);
    packet[5] = (uint8_t)id;
    packet[6] = (uint8_t)(seq >> 8);
    packet[7] = (uint8_t)seq;
    for (i = 0; i < sizeof payload; ++i)
        packet[8 + i] = payload[i];
    checksum = icmp_checksum(packet, ICMP_ECHO_SIZE);
    packet[2] = (uint8_t)(checksum >> 8);
    packet[3] = (uint8_t)checksum;
}

static uint8_t icmp_echo_reply(const uint8_t *packet, uint16_t length,
                               const uint8_t *request, const uint8_t *peer,
                               const uint8_t *local)
{
    uint8_t header, i;
    if (!packet || !request)
        return 0;
    if (length != ICMP_ECHO_SIZE) {
        if (length < 20 + ICMP_ECHO_SIZE || !peer || !local ||
            (packet[0] >> 4) != 4)
            return 0;
        header = (uint8_t)((packet[0] & 15) * 4);
        if (header < 20 || (uint16_t)(header + ICMP_ECHO_SIZE) != length ||
            icmp_word(packet + 2) != length || packet[9] != 1 ||
            (icmp_word(packet + 6) & 0xbfff) != 0 ||
            icmp_checksum(packet, header) != 0)
            return 0;
        for (i = 0; i < 4; ++i)
            if (packet[12 + i] != peer[i] || packet[16 + i] != local[i])
                return 0;
        packet += header;
    }
    /* A bare reply relies on the caller checking its source endpoint. */
    if (packet[0] != 0 || packet[1] != 0 ||
        icmp_checksum(packet, ICMP_ECHO_SIZE) != 0)
        return 0;
    for (i = 4; i < ICMP_ECHO_SIZE; ++i)
        if (packet[i] != request[i])
            return 0;
    return 1;
}

#endif
