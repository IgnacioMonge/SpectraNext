/* Dotted IPv4 input for the two cartridge ping diagnostics. */
#ifndef ICMP_PROOF_TARGET_H
#define ICMP_PROOF_TARGET_H

#include <stdint.h>

static uint8_t usable_peer(const uint8_t *ip)
{
    return ip[0] != 0 && ip[0] != 127 && ip[0] < 224;
}

/* Require ENTER after the fourth octet so a truncated line cannot pass. */
static uint8_t parse_peer(const char *p, uint8_t *ip)
{
    unsigned octet, i, digits;

    for (i = 0; i < 4; ++i) {
        octet = digits = 0;
        while (*p >= '0' && *p <= '9') {
            if (++digits > 3) return 0;
            octet = octet * 10 + (*p++ - '0');
        }
        if (!digits || octet > 255 || (i < 3 && *p++ != '.')) return 0;
        ip[i] = (uint8_t)octet;
    }
    return (*p == '\r' || *p == '\n') && usable_peer(ip);
}

#endif
