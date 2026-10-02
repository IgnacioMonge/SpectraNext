/* Experimental ICMP probe: never infer support from socket allocation. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "spxn_rom.h"
#include "icmp_packet.h"

void con_putc(uint8_t c) SPXN_FASTCALL;
void icmp_snapshot(uint8_t *out) SPXN_FASTCALL;
uint16_t icmp_ticks(void);
void icmp_wait(void);

static uint8_t before[12], after[12], local_ip[4], request[ICMP_ECHO_SIZE];
static uint8_t received[512];
/* ROM SENDTO endpoint: IPv4, remote port, local port. RAW has no ports. */
static uint8_t endpoint[8] = {192, 0, 2, 1, 0, 0, 0, 0};

static void stage(const char *text)
{
    printf("%s", text);
    while (*text) con_putc((uint8_t)*text++);
}

static uint8_t icmp_mode(void)
{
    uint8_t bank, changed = 0, matching = 0;
    for (bank = 0; bank != 12; bank += 3) {
        printf("%u: %02X %02X %02X -> %02X %02X %02X\n",
               (unsigned)(bank / 3), (unsigned)before[bank],
               (unsigned)before[bank + 1], (unsigned)before[bank + 2],
               (unsigned)after[bank], (unsigned)after[bank + 1],
               (unsigned)after[bank + 2]);
        if (memcmp(before + bank, after + bank, 3) != 0) {
            ++changed;
            if (before[bank + 1] == 0 && after[bank + 1] == 0x32 &&
                (after[bank] & 15) == 3 && after[bank + 2] == 1)
                ++matching;
        }
    }
    return changed == 1 && matching == 1;
}

static uint8_t reply_matches(uint16_t length)
{
    if (length > sizeof received) return 0;
    /* W5100 IPRAW retains its source IPv4 + big-endian payload length. */
    if (length == 6 + ICMP_ECHO_SIZE &&
        memcmp(received, endpoint, 4) == 0 &&
        icmp_word(received + 4) == ICMP_ECHO_SIZE)
        return icmp_echo_reply(received + 6, ICMP_ECHO_SIZE,
                               request, endpoint, local_ip);
    /* Bare ICMP lacks a verifiable source and cannot prove this exchange. */
    if (length == ICMP_ECHO_SIZE) return 0;
    return icmp_echo_reply(received, length, request, endpoint, local_ip);
}

static void echo(uint8_t fd)
{
    uint8_t flags, bits, i;
    uint16_t started, length;
    icmp_echo_make(request, icmp_ticks(), 1);
    stage("SEND ECHO TO 192.0.2.1...\n");
    spxn_regs.a = fd;
    spxn_regs.bc = sizeof request;
    spxn_regs.de = (uint16_t)(uintptr_t)request;
    spxn_regs.hl = (uint16_t)(uintptr_t)endpoint;
    flags = spxn_rom_ixcall(ROM_SENDTO);
    printf("SEND CF=%u A=%02X N=%u\n", (unsigned)(flags & ROM_CARRY),
           (unsigned)spxn_regs.a, (unsigned)spxn_regs.bc);
    if ((flags & ROM_CARRY) || spxn_regs.bc != sizeof request) return;
    stage("WAIT ECHO (250 FRAMES)...\n");
    started = icmp_ticks();
    while ((uint16_t)(icmp_ticks() - started) < 250) {
        spxn_regs.a = fd;
        flags = spxn_rom_hlcall(ROM_POLLFD);
        if (flags & ROM_CARRY) {
            printf("POLL ERROR A=%02X\n", (unsigned)spxn_regs.a);
            return;
        }
        bits = (uint8_t)spxn_regs.bc;
        if (!(flags & ROM_ZERO)) {
            if (bits & (SPXN_POLLNVAL | SPXN_POLLHUP)) {
                printf("POLL STOP C=%02X\n", (unsigned)bits);
                return;
            }
            if (bits & SPXN_POLLIN) {
                stage("RECV RAW...\n");
                spxn_regs.a = fd;
                spxn_regs.bc = sizeof received;
                spxn_regs.de = (uint16_t)(uintptr_t)received;
                flags = spxn_rom_hlcall(ROM_RECV);
                length = spxn_regs.bc;
                printf("RECV CF=%u A=%02X N=%u\n", (unsigned)(flags & ROM_CARRY),
                       (unsigned)spxn_regs.a, (unsigned)length);
                if (flags & ROM_CARRY) return;
                if (reply_matches(length)) stage("ICMP ECHO VERIFIED\n");
                else {
                    printf("UNMATCHED RX:");
                    for (i = 0; i < 12 && i < length; ++i)
                        printf(" %02X", (unsigned)received[i]);
                    printf("\n");
                }
                return;
            }
        }
        icmp_wait();
    }
    printf("NO MATCHING ECHO - INCONCLUSIVE\n");
}

int main(void)
{
    uint8_t flags, fd;
    printf("SPX ICMP PROBE 1\n");
    if (spxn_rom_detect() != 1) {
        printf("NO SPECTRANEXT\n");
        return 1;
    }
    spxn_regs.a = 0;
    spxn_regs.de = (uint16_t)(uintptr_t)local_ip;
    flags = spxn_rom_ixcall(ROM_SPECTRANEXT);
    if ((flags & ROM_CARRY) || spxn_regs.bc != 0x0203) {
        printf("WIFI STATUS CF=%u A=%02X BC=%04X\n",
               (unsigned)(flags & ROM_CARRY), (unsigned)spxn_regs.a,
               (unsigned)spxn_regs.bc);
        return 1;
    }
    stage("READ MODE BEFORE...\n");
    icmp_snapshot(before);
    stage("OPEN RAW...\n");
    spxn_regs.a = 0;
    spxn_regs.bc = 3;
    spxn_regs.de = 1;
    flags = spxn_rom_hlcall(ROM_SOCKET);
    fd = spxn_regs.a;
    printf("OPEN CF=%u A=%02X\n", (unsigned)(flags & ROM_CARRY), (unsigned)fd);
    if (flags & ROM_CARRY) return 1;
    stage("READ MODE AFTER (MR SR PROTO)...\n");
    icmp_snapshot(after);
    if (icmp_mode()) echo(fd);
    else printf("ICMP MODE NOT CONFIRMED\nNO PACKET SENT\n");
    stage("CLOSE RAW...\n");
    spxn_regs.a = fd;
    flags = spxn_rom_hlcall(ROM_CLOSE);
    printf("CLOSE CF=%u A=%02X\n", (unsigned)(flags & ROM_CARRY),
           (unsigned)spxn_regs.a);
    stage("ICMPPROBE DONE\n");
    return (flags & ROM_CARRY) ? 1 : 0;
}
