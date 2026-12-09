/* Read the current UTC date and time from a network time server (SNTP).
   The Spectrum has no real-time clock; ask the network when you need one. */
#include <stdint.h>
#include <stdio.h>
#include "spxn.h"
#include "spxtime.h"

/* The z88dk startup disables interrupts; HALT needs them to wait a frame. */
#pragma output CRT_ENABLE_EIDI = 0x03

static uint8_t scratch[SPXTIME_SNTP_PACKET_SIZE];
static struct spxtime_result now;
static const struct spxtime_request request = {
    "pool.ntp.org", scratch, sizeof scratch,
    250u,  /* idle calls (frames) to wait for the answer, about 5 seconds */
    &now
};

/* spxtime_sntp() calls this between polls: let one frame pass. */
void spxtime_idle(void)
{
    __asm
        halt
    __endasm;
}

int main(void)
{
    int16_t result;

    if (spxn_detect() != 1) {
        puts("Spectranext cartridge required");
        return 1;
    }
    puts("Asking pool.ntp.org");
    result = spxtime_sntp(&request);
    if (result < 0) {
        printf("Time request failed: %d\n", result);
        return 1;
    }
    /* FAT date: year since 1980 in bits 15-9, month 8-5, day 4-0. */
    printf("UTC %04u-%02u-%02u %02u:%02u:%02u\n",
           1980u + (now.fat_date >> 9), (now.fat_date >> 5) & 15u,
           now.fat_date & 31u, now.hour, now.minute, now.second);
    return 0;
}
