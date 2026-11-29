/* Cartridge smoke test. Read peripheral status and ping one IPv4 peer. */
#include <stdio.h>
#include "spxinfo.h"
#include "spxinput.h"
#include "spxicmp.h"
#include "spxn_rom.h"
#include "../icmp_proof/target.h"

static uint8_t scratch[SPXICMP_SCRATCH_SIZE];
static uint8_t target[4] = {192, 0, 2, 1};  /* Valid input for the stable fallback check. */
static struct spxicmp_result echo;
static struct spxicmp_request request = {
    target, scratch, sizeof scratch, 0x5350, 0, 250, &echo
};

extern void con_putc(uint8_t c) SPXN_FASTCALL;
static void verdict(const char *text)
{
    printf("%s\n", text);
    while (*text) con_putc(*text++);
    con_putc(10);
}

#ifndef SPXN_HOST
uint16_t spxicmp_ticks(void) { return *(volatile uint16_t *)23672u; }
void spxicmp_idle(void)
{
    __asm
        halt
    __endasm;
}
#endif

static uint8_t select_target(void)
{
    char line[17];  /* Longest dotted IPv4, ENTER and NUL. */
    uint8_t used;
    int key;

    target[0] = 0;  /* Discard the stable fallback's test address. */
    spxn_regs.de = (uint16_t)(uintptr_t)target;
    if (!(spxn_rom_hlcall(0x3E75u) & ROM_CARRY) && usable_peer(target)) return 1;

    printf("Gateway unavailable\n");
    for (;;) {
        printf("Target IPv4:\n");
        used = 0;
        do {
            key = getchar();
            if (key == EOF) return 0;
            if (used < sizeof line - 1) line[used++] = (char)key;
        } while (key != '\n' && key != '\r');
        line[used] = '\0';
        if (parse_peer(line, target)) return 1;
        printf("Invalid IPv4\n");
    }
}

int main(void)
{
    char version[SPXINFO_VERSION_SIZE];
    struct spxinput_gamepad pad;
    struct spxinput_expander expander;
    int16_t result;
    verdict("Spectranext beta API test");
    if (spxinfo_version(version) != SPXN_OK) { verdict("FAIL firmware query"); return 1; }
    verdict(version);
    result = spxinput_expander(SPXINPUT_EXPANDER_POLL, &expander);
    if (!spxinfo_has_beta2()) {
        if (result != SPXN_ENOTSUP || spxicmp_ping(&request) != SPXN_ENOTSUP) {
            verdict("FAIL stable fallback");
            return 1;
        }
        verdict("PASS BETA2 STABLE FALLBACK");
        return 0;
    }
    if (result != SPXN_OK) { verdict("FAIL expander query"); return 1; }
    printf("Expander state %u, progress %u\n", (unsigned)expander.state, (unsigned)expander.progress);
    if (spxinput_gamepad(&pad) != SPXN_OK) { verdict("FAIL gamepad query"); return 1; }
    printf("Gamepad state %u, Kempston %u\n", (unsigned)pad.state, (unsigned)pad.kempston);
    if (!select_target()) { verdict("FAIL target input"); return 1; }
    printf("Ping %u.%u.%u.%u\n", (unsigned)target[0], (unsigned)target[1],
           (unsigned)target[2], (unsigned)target[3]);
    request.sequence = spxicmp_ticks();
    result = spxicmp_ping(&request);
    if (result != SPXN_OK) { printf("Ping error %d\n", result); return 1; }
    printf("ICMP ECHO VERIFIED\n%u frames\n", echo.elapsed_ticks);
    verdict("PASS BETA2 NATIVE ICMP");
    return 0;
}
