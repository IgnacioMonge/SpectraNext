/* One-shot socket capability probe; opening RAW does not prove ICMP. */
#include <stdint.h>
#include <stdio.h>

#include "spxn_rom.h"

void con_putc(uint8_t c) SPXN_FASTCALL;

static uint8_t probe_ip[4];

static void stage(const char *p)
{
    printf("%s", p);
    while (*p) con_putc((uint8_t)*p++);
}

static int finish(int result)
{
    /* The marker means execution finished, never that ICMP is supported. */
    stage("RAWPROBE DONE\n");
    return result;
}

static uint8_t open_socket(uint8_t type, uint16_t protocol)
{
    spxn_regs.a = 0;
    spxn_regs.bc = type;
    spxn_regs.de = protocol;
    spxn_regs.hl = 0;
    return spxn_rom_hlcall(ROM_SOCKET);
}

static uint8_t close_socket(uint8_t fd)
{
    spxn_regs.a = fd;
    return spxn_rom_hlcall(ROM_CLOSE);
}

int main(void)
{
    uint8_t flags, fd, error;
    printf("SPX RAW PROBE 1\n");
    if (spxn_rom_detect() != 1) {
        printf("NO SPECTRANEXT\n");
        return finish(1);
    }
    spxn_regs.a = 0;
    spxn_regs.de = (uint16_t)(uintptr_t)probe_ip;
    flags = spxn_rom_ixcall(ROM_SPECTRANEXT);
    if (flags & ROM_CARRY) {
        printf("STATUS ERROR A=%02X\n", (unsigned)spxn_regs.a);
        return finish(1);
    }
    printf("CONTROLLER %u WIFI %u\n", (unsigned)(spxn_regs.bc >> 8),
           (unsigned)(spxn_regs.bc & 255));
    if (spxn_regs.bc != 0x0203) {
        printf("CONNECT WIFI THEN RETRY\n");
        return finish(1);
    }

    stage("OPEN UDP CONTROL...\n");
    flags = open_socket(SOCK_DGRAM, 0);
    fd = spxn_regs.a;
    printf("UDP CF=%u A=%02X\n", (unsigned)(flags & ROM_CARRY), (unsigned)fd);
    if (flags & ROM_CARRY) {
        printf("CONTROL FAILED - RAW NOT RUN\n");
        return finish(1);
    }
    stage("CLOSE UDP...\n");
    flags = close_socket(fd);
    printf("CLOSE CF=%u A=%02X\n", (unsigned)(flags & ROM_CARRY),
           (unsigned)spxn_regs.a);
    if (flags & ROM_CARRY) {
        printf("CONTROL CLOSE FAILED\n");
        return finish(1);
    }

    /* SOCK_RAW=3 is inherited from the SDK; protocol 1 is experimental. */
    stage("OPEN RAW TYPE=3 PROTO=1...\n");
    flags = open_socket(3, 1);
    fd = spxn_regs.a;
    error = flags & ROM_CARRY;
    printf("RAW CF=%u A=%02X\n", (unsigned)error, (unsigned)fd);
    if (error) {
        printf("RAW REJECTED\nICMP NOT TESTED\n");
        return finish(0);
    }
    stage("CLOSE RAW...\n");
    flags = close_socket(fd);
    printf("CLOSE CF=%u A=%02X\n", (unsigned)(flags & ROM_CARRY),
           (unsigned)spxn_regs.a);
    if (flags & ROM_CARRY) {
        printf("RAW CLOSE FAILED\n");
        return finish(1);
    }
    printf("RAW OPENED - ICMP NOT PROVEN\n");
    return finish(0);
}
