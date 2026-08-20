/* A scripted stand-in for the ROM jump table, for host tests.
 *
 * Each test writes down the calls it expects and what the ROM should
 * answer. Any call that is not next in the script fails the test, which
 * is the point: the rules in docs/driver.md are mostly about which ROM
 * calls happen, in which order, and which ones must not happen at all.
 */

#include "fake_rom.h"
#include "../spxmount_rom.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct spxn_regs spxn_regs;

static struct rom_step script[32];
static int script_len;
static int script_pos;
static int16_t detect_value = 1;
static uint8_t last_error;

void fake_rom_reset(int16_t detect)
{
    memset(script, 0, sizeof script);
    memset(&spxn_regs, 0, sizeof spxn_regs);
    script_len = 0;
    script_pos = 0;
    detect_value = detect;
    last_error = 0u;
}

void fake_rom_expect(struct rom_step step)
{
    if (script_len >= (int)(sizeof script / sizeof script[0])) {
        fprintf(stderr, "fake rom: script full\n");
        exit(1);
    }
    script[script_len++] = step;
}

int fake_rom_drained(void)
{
    return script_pos == script_len;
}

int fake_rom_position(void)
{
    return script_pos;
}

static uint8_t run(uint16_t addr, const char *how)
{
    struct rom_step *s;
    uint8_t flags = 0;

    if (script_pos >= script_len) {
        fprintf(stderr, "fake rom: unexpected %s to $%04X (script done)\n",
                how, addr);
        exit(1);
    }

    s = &script[script_pos++];
    if (s->addr != addr) {
        fprintf(stderr, "fake rom: step %d expected $%04X, got $%04X\n",
                script_pos - 1, s->addr, addr);
        exit(1);
    }
    if (s->check_a && spxn_regs.a != s->want_a) {
        fprintf(stderr, "fake rom: step %d expected A=%u, got %u\n",
                script_pos - 1, s->want_a, spxn_regs.a);
        exit(1);
    }
    if (s->check_bc && spxn_regs.bc != s->want_bc) {
        fprintf(stderr, "fake rom: step %d expected BC=%u, got %u\n",
                script_pos - 1, s->want_bc, spxn_regs.bc);
        exit(1);
    }
    if (s->check_de && spxn_regs.de != s->want_de) {
        fprintf(stderr, "fake rom: step %d expected DE=%u, got %u\n",
                script_pos - 1, s->want_de, spxn_regs.de);
        exit(1);
    }
    if (s->check_hl && spxn_regs.hl != s->want_hl) {
        fprintf(stderr, "fake rom: step %d expected HL=%u, got %u\n",
                script_pos - 1, s->want_hl, spxn_regs.hl);
        exit(1);
    }

    spxn_regs.a = s->out_a;
    spxn_regs.bc = s->out_bc;
    spxn_regs.de = s->out_de;
    spxn_regs.hl = s->out_hl;
    if (s->fill) s->fill(s->fill_arg);
    if (s->carry) {
        flags |= ROM_CARRY;
        last_error = spxn_regs.a;
    }
    if (s->zero) flags |= ROM_ZERO;
    return flags;
}

uint8_t spxn_rom_hlcall(uint16_t addr)
{
    return run(addr, "HLCALL");
}

uint8_t spxn_rom_ixcall(uint16_t addr)
{
    return run(addr, "IXCALL");
}

uint8_t spxmount_rom_mount(const struct spxmount_spec *spec)
{
    /* Make the special IX argument observable through the existing scripted
       register checks. The target bridge carries it in IX on real Z80. */
    spxn_regs.hl = (uint16_t)(uintptr_t)spec;
    return run(ROM_MOUNT, "MOUNT");
}

int16_t spxn_rom_detect(void)
{
    return detect_value;
}

uint8_t spxn_rom_error(void)
{
    return last_error;
}
