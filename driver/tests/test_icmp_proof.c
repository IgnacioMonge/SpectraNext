/* Exercise the same public SDK declarations as the target, with scripted I/O. */
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#define __SPECTRUM__ 1
#define __LIB__
#define __FASTCALL__
#define __CALLEE__
#define __z88dk_fastcall
#define __z88dk_callee

static char *fgets_cons(char *line, size_t n);
static int quiet_printf(const char *fmt, ...) { (void)fmt; return 0; }
#define printf quiet_printf
#define main probe_main
#include "../icmp_proof/main.c"
#undef main
#undef printf

enum traffic { EMPTY, BARE, IPV4, WRONG_PEER, NO_PEER, BAD_DATA, BAD_ID,
               SHORT_PACKET, UNRELATED_THEN_REPLY, READ_ERROR, LONG_COUNT };
static const uint8_t router[] = {192,168,10,1}, host[] = {192,168,10,23};
static const uint8_t local[] = {192,168,10,42};
static int detection, version_ok, online, with_ip, open_fd, sent_len, close_rc;
static unsigned opens, sends, polls, reads, closes, waits;
static const char *build, *keys;
static enum traffic traffic;
static unsigned char poll_error;
static uint16_t frames;
static char logbuf[250];
static size_t loglen;

void con_putc(uint8_t c)
{
    assert(loglen + 1 < sizeof logbuf);
    logbuf[loglen++] = (char)c;
    logbuf[loglen] = 0;
}
uint16_t icmp_ticks(void) { return frames; }
void icmp_wait(void) { ++frames; assert(++waits <= 251); }

int spectranext_detect(void) { return detection; }
int8_t spectranext_get_version(char *out) { strcpy(out, build); return version_ok ? 0 : -1; }
int8_t spectranext_get_controller_status(int8_t *wifi, uint32_t *ip)
{
    *wifi = with_ip ? WIFI_CONNECT_CONNECT_IP_OBTAINED : 0;
    *ip = 0xc0a80a2au;
    return online ? (int8_t)WIFI_CONTROLLER_STATUS_OPERATIONAL : -1;
}
void get_ifconfig_inet(in_addr_t *out) { memcpy(out, local, 4); }
void get_ifconfig_gw(in_addr_t *out) { memcpy(out, router, 4); }
static char *fgets_cons(char *line, size_t n)
{
    if (!keys) return NULL;
    assert(strlen(keys) < n);
    return strcpy(line, keys);
}

int socket_callee(int domain, int type, int proto)
{
    assert(domain == AF_INET && type == SOCK_RAW && proto == IPPROTO_ICMP);
    assert(opens++ == 0);
    return open_fd;
}

int sendto_callee(int fd, void *buf, int n, int flags, struct sockaddr *to, socklen_t tolen)
{
    assert(opens == 1 && sends++ == 0 && fd == open_fd && fd >= 0);
    assert(n == ICMP_ECHO_SIZE && buf == request && flags == 0);
    assert(to->sin_family == AF_INET && to->sin_port == 0 && tolen == sizeof *to);
    assert(!memcmp(&to->sin_addr.s_addr, *keys == '\r' ? router : host, 4));
    assert(request[0] == 8 && icmp_checksum(request, n) == 0);
    return sent_len;
}
unsigned char poll_fd(int fd)
{
    assert(sends == 1 && closes == 0 && fd == open_fd);
    ++polls;
    if (poll_error) return poll_error;
    if (traffic == EMPTY || (reads && traffic != UNRELATED_THEN_REPLY)) return 0;
    return POLLIN;
}

static void checksum_at(uint8_t *p, int size, int offset)
{
    uint16_t sum;
    p[offset] = p[offset+1] = 0;
    sum = icmp_checksum(p, (uint16_t)size);
    p[offset] = (uint8_t)(sum >> 8);
    p[offset+1] = (uint8_t)sum;
}

int recvfrom_callee(int fd, void *buf, int n, int flags, struct sockaddr *from, socklen_t *fromlen)
{
    uint8_t *raw = buf, *reply = raw + (traffic == IPV4 ? 20 : 0);
    ++reads;
    assert(fd == open_fd && polls >= reads && flags == 0 && n == sizeof received);
    assert(fromlen && *fromlen == sizeof *from && !from->sin_addr.s_addr);
    if (traffic == READ_ERROR) return -1;
    if (traffic == LONG_COUNT) return n + 1;
    if (traffic != NO_PEER) from->sin_addr = destination.sin_addr;
    if (traffic == WRONG_PEER || (traffic == UNRELATED_THEN_REPLY && reads == 1))
        ((uint8_t *)&from->sin_addr.s_addr)[3] ^= 1;
    if (traffic == IPV4) {
        memset(raw, 0, 20);
        raw[0] = 0x45; raw[3] = 20 + ICMP_ECHO_SIZE; raw[8] = 64; raw[9] = 1;
        memcpy(raw + 12, &destination.sin_addr.s_addr, 4);
        memcpy(raw + 16, local, 4);
        checksum_at(raw, 20, 10);
    }
    memcpy(reply, request, ICMP_ECHO_SIZE);
    reply[0] = 0;
    if (traffic == BAD_ID) reply[4] ^= 1;
    checksum_at(reply, ICMP_ECHO_SIZE, 2);
    if (traffic == BAD_DATA) reply[9] ^= 1;
    return (int)(reply - raw) + ICMP_ECHO_SIZE - (traffic == SHORT_PACKET);
}
int sockclose(int fd) { assert(fd == open_fd && fd >= 0 && closes++ == 0); return close_rc; }

static void reset(void)
{
    detection = version_ok = online = with_ip = 1;
    open_fd = 215; sent_len = ICMP_ECHO_SIZE; close_rc = 0;
    opens = sends = reads = closes = polls = waits = loglen = poll_error = 0;
    logbuf[0] = 0;
    frames = 0xfffa;
    build = "2.0-79607872"; keys = "192.168.10.23\n"; traffic = BARE;
}
static void check(int success)
{
    assert(probe_main() == (success ? 0 : 1));
    assert((strstr(logbuf, "ICMP ECHO VERIFIED") != NULL) == success);
    assert(closes == (opens && open_fd >= 0 ? 1u : 0u));
}

int main(void)
{
    static const char *invalid[] = {"x\n", "1.2.3\n", "1.2.3.4.5\n", "1.2.3.999\n",
        "1.2..3\n", "1.2.3.4x\n", "0.0.0.0\n", "224.0.0.1\r", "127.0.0.1\r", NULL};
    unsigned i;
    enum traffic t;
    reset(); detection = -1; check(0); assert(!opens);
    reset(); version_ok = 0; check(0); assert(!opens);
    reset(); build = "1.6-5fa04408"; check(0); assert(!opens);
    reset(); build = "2.1-981cb29b"; check(1);
    reset(); online = 0; check(0); assert(!opens);
    reset(); with_ip = 0; check(0); assert(!opens);
    for (i = 0; i < sizeof invalid / sizeof invalid[0]; ++i) {
        reset(); keys = invalid[i]; check(0); assert(!opens);
    }
    reset(); open_fd = -1; check(0); assert(!sends && !closes);
    reset(); sent_len = -1; check(0); assert(!polls);
    reset(); sent_len--; check(0); assert(!polls);
    reset(); poll_error = POLLIN | POLLNVAL; check(0); assert(!reads);
    reset(); poll_error = POLLHUP; check(0); assert(!reads);
    for (t = EMPTY; t <= LONG_COUNT; ++t) {
        reset(); traffic = t;
        check(t == BARE || t == IPV4 || t == UNRELATED_THEN_REPLY);
        if (t == EMPTY || (t >= WRONG_PEER && t <= SHORT_PACKET)) assert(waits == 251);
        if (t == UNRELATED_THEN_REPLY) assert(reads == 2);
    }
    reset(); keys = "\r"; open_fd = 0; check(1);
    reset(); close_rc = -1; check(0); assert(strstr(logbuf, "CLOSE FAILED"));
    puts("ICMP SDK probe: target input, validated replies, errors, timeout and close passed");
    return 0;
}
