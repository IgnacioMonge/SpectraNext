/* Test the signed Vault prompts with a disposable value. */
#pragma output CRT_ENABLE_EIDI = 0x03
#include <stdio.h>
#include <string.h>
#include "spxvault.h"

static const char name[] = "spectranext.example.vault";
static const char expected[] = "vault-ok";

int main(void)
{
    unsigned char value[sizeof expected - 1];
    int16_t result;
    int action;
    uint8_t i;
    int exit_code = 1;

    if (spxn_detect() != 1) {
        puts("Spectranext cartridge required");
        return 1;
    }
    result = spxvault_exists(name);
    if (result < 0) {
        printf("Vault unavailable (%d)\n", result);
        return 1;
    }
    puts(name);
    puts(result ? "R read, D delete, Q quit" : "I import vault-ok, Q quit");
    action = getchar();
    if (!result && (action == 'I' || action == 'i')) {
        result = spxvault_request(name, "Enter vault-ok for this test", value, sizeof value);
    } else if (result && (action == 'R' || action == 'r')) {
        result = spxvault_read(name, value, sizeof value);
    } else if (result && (action == 'D' || action == 'd')) {
        result = spxvault_delete(name);
        printf("Delete result %d\n", result);
        return result != 0;
    } else {
        return 0;
    }
    if (result < 0) {
        printf("Vault result %d\n", result);
    } else if (result != sizeof value || memcmp(value, expected, sizeof value)) {
        puts("Unexpected test value");
    } else {
        puts("PASS: eight test bytes matched");
        exit_code = 0;
    }
    for (i = 0; i < sizeof value; ++i) ((volatile unsigned char *)value)[i] = 0;
    return exit_code;
}
