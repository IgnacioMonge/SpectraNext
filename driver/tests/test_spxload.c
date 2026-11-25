/* Host tests for the op 8 bulk loader (spxload.h). */

#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../spxload.h"
#include "fake_rom.h"

const uint8_t *spxload_request(void);

static void test_request_layout(void)
{
    static const char path[] = "/ATLAS.OVL";
    const uint8_t *req;
    uint32_t loaded = 0u;
    struct rom_step s = { 0 };

    fake_rom_reset(1);
    s.addr = ROM_SPECTRANEXT;
    s.check_a = 1u;
    s.want_a = 8u;
    s.out_de = 0x0001u;          /* DEHL = 0x00011000 */
    s.out_hl = 0x1000u;
    fake_rom_expect(s);
    assert(spxload_pages(path, 0x12345678u, 0xC2u, 0x0123u,
                         0x00011000u, &loaded) == SPXN_OK);
    assert(loaded == 0x00011000u);
    req = spxload_request();
    assert(memcmp(req, path, sizeof path) == 0);
    assert(req[0x80] == 0x78u && req[0x81] == 0x56u && req[0x82] == 0x34u &&
           req[0x83] == 0x12u);
    assert(req[0x84] == 0xC2u);
    assert(req[0x85] == 0x23u && req[0x86] == 0x01u);
    assert(req[0x87] == 0x00u && req[0x88] == 0x10u && req[0x89] == 0x01u &&
           req[0x8A] == 0x00u);
    assert(fake_rom_drained());

    s = (struct rom_step){ 0 };
    s.addr = ROM_SPECTRANEXT;
    s.carry = 1u;
    s.out_a = 1u;
    fake_rom_expect(s);
    assert(spxload_pages(path, 0u, 0xC0u, 0u, 16u, &loaded) == SPXN_EROM);
    assert(fake_rom_drained());
}

static void test_guards(void)
{
    static char long_path[SPXLOAD_PATH_MAX + 1u];
    uint32_t loaded;

    memset(long_path, 'a', sizeof long_path);
    long_path[0] = '/';
    long_path[sizeof long_path - 1u] = '\0';

    fake_rom_reset(1);
    assert(spxload_pages(0, 0u, 0xC0u, 0u, 1u, &loaded) == SPXN_EINVAL);
    assert(spxload_pages("REL.BIN", 0u, 0xC0u, 0u, 1u, &loaded) == SPXN_EINVAL);
    assert(spxload_pages("/A", 0u, 0xBFu, 0u, 1u, &loaded) == SPXN_EINVAL);
    assert(spxload_pages("/A", 0u, 0xE0u, 0u, 1u, &loaded) == SPXN_EINVAL);
    assert(spxload_pages("/A", 0u, 0xC0u, 0x1000u, 1u, &loaded) == SPXN_EINVAL);
    assert(spxload_pages("/A", 0u, 0xC0u, 0u, 0u, &loaded) == SPXN_EINVAL);
    /* The span may cross pages but not run past $DF. */
    assert(spxload_pages("/A", 0u, 0xDFu, 0x0001u, 0x1000u, &loaded) ==
           SPXN_EINVAL);
    assert(spxload_pages("/A", 0u, 0xDFu, 1u, UINT32_MAX, &loaded) ==
           SPXN_EINVAL);
    assert(spxload_pages("/A", 0u, 0xC0u, 0u, 1u, 0) == SPXN_EINVAL);
    assert(spxload_pages(long_path, 0u, 0xC0u, 0u, 1u, &loaded) == SPXN_EINVAL);
    assert(fake_rom_position() == 0);

    struct rom_step last = { 0 };
    last.addr = ROM_SPECTRANEXT;
    last.out_hl = 0x0FFFu;
    fake_rom_expect(last);
    assert(spxload_pages("/A", 0u, 0xDFu, 1u, 0x0FFFu, &loaded) == SPXN_OK);
    assert(loaded == 0x0FFFu && fake_rom_drained());

    fake_rom_reset(0);
    assert(spxload_pages("/A", 0u, 0xC0u, 0u, 1u, &loaded) == SPXN_ENOTSUP);
    assert(fake_rom_position() == 0);
}

int main(void)
{
    test_request_layout();
    test_guards();
    puts("all op 8 loader rules hold");
    return 0;
}
