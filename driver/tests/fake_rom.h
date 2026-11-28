#ifndef FAKE_ROM_H
#define FAKE_ROM_H

#include <stdint.h>

#include "../spxn.h"
#include "../spxn_rom.h"

struct rom_step {
    uint16_t addr;      /* ROM entry the driver must call next */
    uint8_t  carry;     /* answer with carry set: an error */
    uint8_t  zero;      /* answer with Z set: POLLFD idle */
    uint8_t  out_a;     /* A on return, e.g. a new fd */
    uint16_t out_bc;    /* BC on return, e.g. bytes sent or poll flags */
    uint16_t out_de;    /* DE on return, e.g. high word from LSEEK */
    uint16_t out_hl;    /* HL on return, e.g. low word from LSEEK */

    uint8_t  check_a;   /* also assert on what the driver passed in */
    uint8_t  want_a;
    uint8_t  check_bc;
    uint16_t want_bc;
    uint8_t  check_de;
    uint16_t want_de;
    uint8_t  check_hl;
    uint16_t want_hl;

    /* Lets a test write into the buffer the driver handed over, the way
       a real STAT or READ would. */
    void (*fill)(void *arg);
    void *fill_arg;
};

void fake_rom_reset(int16_t detect);
void fake_rom_tnfs_path(const char *source);
void fake_rom_expect(struct rom_step step);
int  fake_rom_drained(void);
int  fake_rom_position(void);
void spxn_rom_error_set(uint8_t error);

#endif
