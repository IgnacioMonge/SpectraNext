/* One IPv4 echo exchange through the official SDK's paged socket library. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sockpoll.h>
#include <spectranet.h>
#include <spectranext.h>
#include "icmp_packet.h"
#include "target.h"

void con_putc(uint8_t c) __z88dk_fastcall;
uint16_t icmp_ticks(void);
void icmp_wait(void);

static struct sockaddr_in destination, sender;
static uint8_t request[ICMP_ECHO_SIZE], received[512];
static in_addr_t local_addr;

static void stage(const char *s)
{
    printf("%s\n", s);
    while (*s) con_putc((uint8_t)*s++);
    con_putc('\n');
}

static void print_ip(const uint8_t *ip)
{
    printf("%u.%u.%u.%u", (unsigned)ip[0], (unsigned)ip[1],
           (unsigned)ip[2], (unsigned)ip[3]);
}

static uint8_t target_input(void)
{
    char line[18];
    uint8_t *ip = (uint8_t *)&destination.sin_addr.s_addr;
    const char *p;

    get_ifconfig_gw(&destination.sin_addr.s_addr);
    if (usable_peer(ip)) {
        printf("ENTER for gateway ");
        print_ip(ip);
        printf("\n");
    }
    printf("Target IPv4: ");
    if (!fgets_cons(line, sizeof line)) return 0;
    p = line;
    if (*p == '\r' || *p == '\n') return usable_peer(ip);
    return parse_peer(p, ip);
}

static uint8_t echo(int fd)
{
    socklen_t fromlen;
    uint16_t start, elapsed, ignored = 0;
    int n;
    uint8_t events;
    const uint8_t *peer = (const uint8_t *)&destination.sin_addr.s_addr;
    printf("SEND to ");
    print_ip(peer);
    printf("\n");
    start = icmp_ticks();
    icmp_echo_make(request, start, 1);
    n = sendto(fd, request, sizeof request, 0, &destination, sizeof destination);
    if (n != ICMP_ECHO_SIZE) {
        printf("SENDTO returned %d\n", n);
        return 0;
    }
    while ((uint16_t)(icmp_ticks() - start) < 250u) {
        events = poll_fd(fd);
        if (events & (POLLNVAL | POLLHUP)) {
            printf("POLL flags %u\n", (unsigned)events);
            return 0;
        }
        if (events & POLLIN) {
            /* The SDK writes the peer IPv4 and port, but leaves fromlen alone. */
            memset(&sender, 0, sizeof sender);
            fromlen = sizeof sender;
            n = recvfrom(fd, received, sizeof received, 0, &sender, &fromlen);
            elapsed = (uint16_t)(icmp_ticks() - start);
            if (n < 0 || n > (int)sizeof received) {
                printf("RECVFROM returned %d\n", n);
                return 0;
            }
            if (!memcmp(&sender.sin_addr.s_addr, peer, 4) &&
                icmp_echo_reply(received, (uint16_t)n, request, peer,
                                (const uint8_t *)&local_addr)) {
                printf("Reply from ");
                print_ip(peer);
                printf("\n%u bytes, RTT %u frames\n", (unsigned)n, (unsigned)elapsed);
                return 1;
            }
            if (!ignored) {
                printf("Unmatched %d bytes from ", n);
                print_ip((const uint8_t *)&sender.sin_addr.s_addr);
                printf("\n");
            }
            ++ignored;
        }
        icmp_wait();
    }
    printf("TIMEOUT: %u unmatched\n", (unsigned)ignored);
    return 0;
}

int main(void)
{
    char version[SPECTRANEXT_VERSION_SIZE];
    int fd;
    uint8_t matched;
    int8_t wifi;
    uint32_t status_ip;

    stage("SPX PING / SDK");
    if (spectranext_detect() != 1 || spectranext_get_version(version) < 0) {
        stage("CANNOT READ SPECTRANEXT BUILD");
        return 1;
    }
    version[sizeof version - 1] = 0;
    printf("Firmware %s\n", version);
    if (strncmp(version, "2.0-", 4) && strncmp(version, "2.1-", 4)) {
        stage("REQUIRES FIRMWARE 2.0 OR 2.1");
        return 1;
    }
    if (spectranext_get_controller_status(&wifi, &status_ip) != WIFI_CONTROLLER_STATUS_OPERATIONAL ||
        wifi != WIFI_CONNECT_CONNECT_IP_OBTAINED) {
        stage("WIFI NOT READY");
        return 1;
    }
    get_ifconfig_inet(&local_addr);
    destination.sin_family = AF_INET;
    destination.sin_port = 0;
    icmp_wait(); /* Enable frame interrupts for the ROM keyboard and the timeout. */
    if (!target_input()) {
        stage("INVALID TARGET");
        return 1;
    }
    stage("OPEN RAW ICMP");
    fd = socket(AF_INET, SOCK_RAW, IPPROTO_ICMP);
    if (fd < 0) {
        stage("SOCKET FAILED");
        return 1;
    }
    matched = echo(fd);
    if (sockclose(fd) < 0) {
        stage("CLOSE FAILED");
        return 1;
    }
    stage(matched ? "ICMP ECHO VERIFIED" : "ECHO NOT VERIFIED");
    return matched ? 0 : 1;
}
