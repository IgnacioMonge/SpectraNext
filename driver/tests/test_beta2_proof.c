/* Run the native TAP entry point with the cartridge and keyboard scripted. */
#include <assert.h>
#include <stdio.h>
#include <string.h>

static const char *keys;
static int proof_key(void)
{
    assert(keys != NULL);
    return *keys ? (unsigned char)*keys++ : EOF;
}

static int quiet_printf(const char *fmt, ...) { (void)fmt; return 0; }
#undef getchar
#define getchar proof_key
#define printf quiet_printf
#define main proof_main
#include "../beta2_proof/main.c"
#undef main
#undef printf
#undef getchar

struct spxn_regs spxn_regs;
static const uint8_t *rom_gateway;
static uint8_t flags, sent_to[4];
static unsigned pings;

void con_putc(uint8_t c) { (void)c; }
uint16_t spxicmp_ticks(void) { return 1; }
int16_t spxinfo_version(char *out) { strcpy(out, "2.0-79607872"); return SPXN_OK; }
uint8_t spxinfo_has_beta2(void) { return 1; }
int16_t spxinput_expander(uint8_t action, struct spxinput_expander *out)
{
    assert(action == SPXINPUT_EXPANDER_POLL);
    memset(out, 0, sizeof *out);
    return SPXN_OK;
}
int16_t spxinput_gamepad(struct spxinput_gamepad *out)
{
    memset(out, 0, sizeof *out);
    return SPXN_OK;
}
uint8_t spxn_rom_hlcall(uint16_t entry)
{
    assert(entry == 0x3e75 && spxn_regs.de == (uint16_t)(uintptr_t)request.ip4be);
    if (rom_gateway) memcpy((void *)request.ip4be, rom_gateway, 4);
    return flags;
}
int16_t spxicmp_ping(const struct spxicmp_request *req)
{
    ++pings;
    memcpy(sent_to, req->ip4be, 4);
    return SPXN_OK;
}

static void check(const uint8_t *gw, uint8_t rom_flags, const char *input,
                  const uint8_t *expected)
{
    rom_gateway = gw;
    flags = rom_flags;
    keys = input;
    pings = 0;
    assert(proof_main() == (expected ? 0 : 1));
    assert(pings == (expected ? 1u : 0u));
    if (expected) assert(memcmp(sent_to, expected, 4) == 0);
    assert(keys == NULL || *keys == '\0');
}

int main(void)
{
    static const uint8_t router[] = {192, 168, 0, 1}, other[] = {10, 0, 0, 2};
    static const uint8_t broadcast[] = {255, 255, 255, 255}, zero[] = {0, 0, 0, 0};
    static const uint8_t longest[] = {223, 255, 255, 254};

    check(router, 0, NULL, router);
    check(broadcast, 0, "192.168.0.1\n", router);
    check(router, ROM_CARRY, "10.0.0.2\r", other);
    check(NULL, 0, "10.0.0.2\n", other);
    check(zero, 0, "\n127.0.0.1\n224.0.0.1\n255.255.255.255\n"
                   "1.2.3\n256.2.3.4\n10.0.0.2x\n", NULL);
    check(broadcast, 0, "223.255.255.2544192.168.0.1\n223.255.255.254\r", longest);
    check(broadcast, 0, "192.168.0.1", NULL);
    puts("Native TAP: automatic gateway, manual IPv4, invalid lines and EOF passed");
    return 0;
}
