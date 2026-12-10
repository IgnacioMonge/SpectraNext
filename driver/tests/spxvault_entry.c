#include "../spxvault.h"

int16_t spxvault_test_entry(void)
{
    uint8_t mode = *(volatile uint8_t *)0x9200;
    const char *name = *(const char * volatile *)0x9201;
    void *buffer = *(void * volatile *)0x9203;
    uint16_t length = *(volatile uint16_t *)0x9205;
    const char *description = *(const char * volatile *)0x9207;
    switch (mode) {
    case 0: return spxvault_read(name, buffer, length);
    case 1: return spxvault_write(name, buffer, length);
    case 2: return spxvault_request(name, description, buffer, length);
    case 3: return spxvault_exists(name);
    default: return spxvault_delete(name);
    }
}
