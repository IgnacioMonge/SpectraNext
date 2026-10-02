/* Host gates for the allocation-only RAW capability probe. */
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

static int probe_printf(const char *format, ...);
#define printf probe_printf
#define main raw_probe_main
#include "../raw_proof/main.c"
#undef main
#undef printf

enum call { STATUS, SOCKET, CLOSE };
struct step {
    enum call call;
    uint8_t flags, a;
    uint16_t bc, de;
};

struct spxn_regs spxn_regs;
static struct step steps[8];
static unsigned planned, consumed, detects;
static int16_t detection;
static char output[4096], marker[256];
static size_t output_len, marker_len;

static int probe_printf(const char *format, ...)
{
    int count;
    va_list args;
    va_start(args, format);
    count = vsnprintf(output + output_len, sizeof output - output_len,
                      format, args);
    va_end(args);
    assert(count >= 0 && (size_t)count < sizeof output - output_len);
    output_len += (size_t)count;
    return count;
}

void con_putc(uint8_t c)
{
    assert(marker_len + 1 < sizeof marker);
    marker[marker_len++] = (char)c;
    marker[marker_len] = '\0';
}

static void expect(enum call call, uint8_t flags, uint8_t a,
                   uint16_t bc, uint16_t de)
{
    assert(planned < sizeof steps / sizeof steps[0]);
    steps[planned++] = (struct step){ call, flags, a, bc, de };
}

static struct step next(enum call call)
{
    struct step step;
    assert(consumed < planned);
    step = steps[consumed++];
    assert(step.call == call);
    assert(detects == 1);
    return step;
}

int16_t spxn_rom_detect(void)
{
    assert(detects++ == 0 && consumed == 0);
    return detection;
}

uint8_t spxn_rom_ixcall(uint16_t addr)
{
    struct step step = next(STATUS);
    assert(addr == ROM_SPECTRANEXT && spxn_regs.a == 0);
    assert(spxn_regs.de == (uint16_t)(uintptr_t)probe_ip);
    /* Host pointers cannot round-trip through the Z80's 16-bit DE. */
    memcpy(probe_ip, "\xC0\xA8\x01\x64", sizeof probe_ip);
    spxn_regs.a = step.a;
    spxn_regs.bc = step.bc;
    return step.flags;
}

uint8_t spxn_rom_hlcall(uint16_t addr)
{
    struct step step;
    assert(addr == ROM_SOCKET || addr == ROM_CLOSE);
    step = next(addr == ROM_SOCKET ? SOCKET : CLOSE);
    if (addr == ROM_SOCKET) {
        assert(spxn_regs.a == 0 && spxn_regs.hl == 0);
        assert(spxn_regs.bc == step.bc && spxn_regs.de == step.de);
    } else {
        assert(spxn_regs.a == step.a);
        if (step.a == 0xD7) {
            const char *closing = "CLOSE RAW...\n";
            assert(marker_len >= strlen(closing));
            assert(strcmp(marker + marker_len - strlen(closing), closing) == 0);
            assert(strstr(marker, "RAWPROBE DONE") == NULL);
        }
    }
    spxn_regs.a = step.a;
    return step.flags;
}

static void reset(int16_t detected)
{
    detection = detected;
    planned = consumed = detects = 0;
    output_len = marker_len = 0;
    output[0] = marker[0] = '\0';
    memset(&spxn_regs, 0, sizeof spxn_regs);
    memset(probe_ip, 0, sizeof probe_ip);
}

static void online(void)
{
    reset(1);
    expect(STATUS, 0, 0, 0x0203, 0);
}

static void udp_control(void)
{
    expect(SOCKET, 0, 0xA5, SOCK_DGRAM, 0);
    expect(CLOSE, 0, 0xA5, 0, 0);
}

static void run(int result, const char *message)
{
    const char *done = "RAWPROBE DONE\n";
    assert(raw_probe_main() == result);
    assert(detects == 1 && consumed == planned);
    assert(strstr(output, message) != NULL);
    assert(marker_len >= strlen(done));
    assert(strcmp(marker + marker_len - strlen(done), done) == 0);
    assert(strstr(output, "ICMP SUPPORTED") == NULL);
}

static void test_prerequisites(void)
{
    int16_t detected;
    uint16_t status;
    for (detected = -1; detected <= 0; ++detected) {
        reset(detected);
        run(1, "NO SPECTRANEXT");
    }
    reset(1);
    expect(STATUS, ROM_CARRY, 0xE1, 0x0203, 0);
    run(1, "STATUS ERROR A=E1");
    for (status = 0x0103; status <= 0x0202; status += 0x00FF) {
        reset(1);
        expect(STATUS, 0, 0, status, 0);
        run(1, "CONNECT WIFI THEN RETRY");
    }
}

static void test_udp_errors(void)
{
    online();
    expect(SOCKET, ROM_CARRY, 0xE2, SOCK_DGRAM, 0);
    run(1, "CONTROL FAILED - RAW NOT RUN");
    assert(strstr(output, "UDP CF=1 A=E2") != NULL);

    online();
    expect(SOCKET, 0, 0xA5, SOCK_DGRAM, 0);
    expect(CLOSE, ROM_CARRY, 0xA5, 0, 0);
    run(1, "CONTROL CLOSE FAILED");
}

static void test_raw_rejected(void)
{
    online();
    udp_control();
    expect(SOCKET, ROM_CARRY, 0xE3, 3, 1);
    run(0, "RAW REJECTED\nICMP NOT TESTED");
    assert(strstr(output, "RAW CF=1 A=E3") != NULL);
}

static void test_raw_opened(void)
{
    online();
    udp_control();
    expect(SOCKET, 0, 0xD7, 3, 1);
    expect(CLOSE, 0, 0xD7, 0, 0);
    run(0, "RAW OPENED - ICMP NOT PROVEN");
    assert(strstr(output, "RAW CF=0 A=D7") != NULL);
}

static void test_raw_close_error(void)
{
    online();
    udp_control();
    expect(SOCKET, 0, 0xD7, 3, 1);
    expect(CLOSE, ROM_CARRY, 0xD7, 0, 0);
    run(1, "RAW CLOSE FAILED");
    assert(strstr(output, "CLOSE CF=1 A=D7") != NULL);
}

int main(void)
{
    test_prerequisites();
    test_udp_errors();
    test_raw_rejected();
    test_raw_opened();
    test_raw_close_error();
    puts("raw proof host gates hold");
    return 0;
}
