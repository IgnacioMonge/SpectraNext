/* Host tests for the optional long OPEN (docs/storage.md). The scripted ROM
   captures the path while the driver has it laid out for the controller. */
#include "fake_rom.h"
#include "../spxf.h"
#include "../spxinfo.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static uint8_t reviewed;
static char buffer[SPXF_LONG_PATH_SIZE + 1u];
static char original[SPXF_LONG_PATH_SIZE + 1u];
static char seen[SPXF_LONG_PATH_SIZE + 1u];

uint8_t spxinfo_has_beta2(void) { return reviewed; }

static void capture(void *arg)
{
    (void)arg;
    memcpy(seen, buffer, sizeof seen);
}

/* A path with an n-byte name, a guard byte after the documented capacity. */
static void make(const char *prefix, unsigned n)
{
    unsigned p = (unsigned)strlen(prefix), i;

    memset(buffer, 0x5A, sizeof buffer);
    memcpy(buffer, prefix, p);
    for (i = 0; i < n; ++i) buffer[p + i] = (char)('a' + i % 26u);
    buffer[p + n] = 0;
    memcpy(original, buffer, sizeof original);
}

static void reset(void)
{
    uint8_t left = spxf_open_count();
    struct rom_step s = { 0 };

    fake_rom_reset(1);
    s.addr = ROM_VCLOSE;
    while (left--) fake_rom_expect(s);
    spxf_close_all();
    fake_rom_reset(1);
    reviewed = 1;
}

static struct rom_step open_step(uint16_t flags)
{
    struct rom_step s = { 0 };
    s.addr = ROM_OPEN;
    s.check_hl = s.check_de = s.check_bc = 1;
    s.want_hl = (uint16_t)(uintptr_t)buffer;
    s.want_de = flags;
    s.want_bc = 0x1A4;
    s.out_a = 7;
    s.fill = capture;
    return s;
}

static void test_long_layout(void)
{
    static const char *const prefixes[] = { "", "3:" };
    static const unsigned sizes[] = { 128, 129, 131, 132, 250, 253, 300, 507 };
    unsigned i, j, carry;

    for (i = 0; i < 2; ++i)
        for (j = 0; j < sizeof sizes / sizeof sizes[0]; ++j)
            for (carry = 0; carry < 2; ++carry) {
                unsigned p = (unsigned)strlen(prefixes[i]), n = sizes[j], k;
                struct rom_step s = open_step(SPXF_RDONLY | 0x8000u);

                reset();
                make(prefixes[i], n);
                s.carry = (uint8_t)carry;
                fake_rom_expect(s);
                assert(spxf_open_long(buffer, SPXF_RDONLY, 0x1A4) ==
                       (carry ? SPXN_EROM : 7));
                /* The ROM writes flags and mode over bytes 128..131. */
                assert(!memcmp(seen, original, p + 128u));
                for (k = 0; k < 4; ++k)
                    assert(seen[p + 128u + k] && seen[p + 128u + k] != ' ');
                assert(!memcmp(seen + p + 132u, original + p + 128u, n - 127u));
                /* The caller gets its string back; the guard never moves. */
                assert(!strcmp(buffer, original));
                assert(buffer[SPXF_LONG_PATH_SIZE] == 0x5A);
                assert(spxf_open_count() == !carry);
                assert(fake_rom_drained());
            }
}

static void test_short_and_tnfs_use_plain_open(void)
{
    struct rom_step s = open_step(SPXF_RDONLY);

    reset();
    reviewed = 0;                 /* no firmware requirement for these */
    make("2:", 127);
    fake_rom_expect(s);
    assert(spxf_open_long(buffer, SPXF_RDONLY, 0x1A4) == 7);
    assert(!memcmp(seen, original, sizeof seen));

    make("2:", 200);
    fake_rom_tnfs_path(buffer);
    fake_rom_expect(s);
    assert(spxf_open_long(buffer, SPXF_RDONLY, 0x1A4) == 7);
    assert(!memcmp(seen, original, sizeof seen));
    make("2:", 300);              /* over TNFS's own 255-byte total */
    assert(spxf_open_long(buffer, SPXF_RDONLY, 0x1A4) == SPXN_EINVAL);
    assert(fake_rom_drained());
}

static void test_refusals_leave_the_path_alone(void)
{
    unsigned i;

    reset();
    assert(spxf_open_long(0, SPXF_RDONLY, 0) == SPXN_EINVAL);
    make("", 0);
    assert(spxf_open_long(buffer, SPXF_RDONLY, 0) == SPXN_EINVAL);
    make("3:", 508);
    assert(spxf_open_long(buffer, SPXF_RDONLY, 0) == SPXN_EINVAL);
    assert(!memcmp(buffer, original, sizeof buffer));
    /* The dispatcher may trim backwards from byte 254, so refuse any space. */
    make("", 300);
    original[250] = buffer[250] = ' ';
    assert(spxf_open_long(buffer, SPXF_RDONLY, 0) == SPXN_EINVAL);
    reviewed = 0;
    make("", 128);
    assert(spxf_open_long(buffer, SPXF_RDONLY, 0) == SPXN_ENOTSUP);
    assert(!memcmp(buffer, original, sizeof buffer));
    assert(fake_rom_position() == 0);

    reviewed = 1;
    for (i = 0; i < 4; ++i) {
        struct rom_step s = { 0 };
        s.addr = ROM_OPEN;
        s.out_a = (uint8_t)(10u + i);
        fake_rom_expect(s);
        assert(spxf_open("/A", SPXF_RDONLY, 0) == (int16_t)(10u + i));
    }
    make("", 200);
    assert(spxf_open_long(buffer, SPXF_RDONLY, 0) == SPXF_EMAXOPEN);
    assert(!memcmp(buffer, original, sizeof buffer));
    assert(fake_rom_drained());
}

int main(void)
{
    test_long_layout();
    test_short_and_tnfs_use_plain_open();
    test_refusals_leave_the_path_alone();
    reset();
    puts("all long OPEN rules hold");
    return 0;
}
