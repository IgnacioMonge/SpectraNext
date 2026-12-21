#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../spxcfg.c"

struct spxn_regs spxn_regs;
#ifdef SPXN_ROM_HELD
uint8_t spxn_rom_held;
#endif
static const char *version;
static uint8_t supported, fail, expected_a;
static uint16_t expected_function, expected_de;
static unsigned calls, reads;
static int16_t read_result;
static char out[SPXCFG_STRING_SIZE + 1];

int16_t spxinfo_version(char *out_version)
{
    strcpy(out_version, version);
    return supported ? SPXN_OK : SPXN_ENOTSUP;
}
uint8_t spxn_rom_ixcall(uint16_t addr)
{
    assert(addr == ROM_MODULECALL && spxn_regs.hl == expected_function);
    assert(spxn_regs.hl != 0xfe03 && spxn_regs.hl != 0xfe04);
    ++calls;
    if (expected_function == 0xfe02 || expected_function == 0xfe06 ||
        expected_function == 0xfe0a) assert(spxn_regs.de == expected_de);
    if (expected_function == 0xfe0a) assert(spxn_regs.a == expected_a);
    return fail ? ROM_CARRY : 0;
}
int16_t spxcfg_rom_get(void)
{
    assert(spxn_regs.a == expected_a);
    assert(spxn_regs.de == (uint16_t)(uintptr_t)out);
    ++reads;
    if (read_result == SPXN_OK) strcpy(out, "value");
    return read_result;
}
static void reset(void)
{
    spxcfg_private_state = calls = reads = 0;
    supported = 1; fail = expected_a = 0;
    expected_function = expected_de = 0;
    read_result = SPXN_OK;
    version = "2.0-79607872";
    memset(out, 0xa5, sizeof out);
}
static void copy_select(void)
{
    expected_function = 0xfe01; assert(spxcfg_copy() == SPXN_OK);
    expected_function = 0xfe02; expected_de = 0x1234;
    assert(spxcfg_find_section(0x1234) == SPXN_OK);
}
int main(void)
{
    unsigned i;
    char maximum[255], too_long[256], unterminated[255];
    const char *unsupported[] = {"1.5-64bb0624", "1.6-5fa04408", "2.0-other", "1.4-old"};
    memset(maximum, 'X', 254); maximum[254] = 0;
    memset(too_long, 'X', 255); too_long[255] = 0;
    memset(unterminated, 'X', sizeof unterminated);
    reset();
    assert(spxcfg_commit() == SPXN_EBADSTATE);
    assert(spxcfg_abandon() == SPXN_EBADSTATE);
    assert(spxcfg_find_section(1) == SPXN_EBADSTATE);
    assert(spxcfg_create_section(1) == SPXN_EBADSTATE);
    assert(spxcfg_get_string(0, out, sizeof out) == SPXN_EBADSTATE);
    assert(spxcfg_set_string(0, "X") == SPXN_EBADSTATE && !calls);
    reset(); supported = 0; assert(spxcfg_copy() == SPXN_ENOTSUP && !calls);
    for (i = 0; i < sizeof unsupported / sizeof unsupported[0]; ++i) {
        reset(); version = unsupported[i]; assert(spxcfg_copy() == SPXN_ENOTSUP && !calls);
    }
    reset(); version = "1.5-540277fd"; expected_function = 0xfe01;
    assert(spxcfg_copy() == SPXN_OK);
    reset(); version = "2.1-981cb29b"; expected_function = 0xfe01;
    assert(spxcfg_copy() == SPXN_OK);
    reset(); version = "2.1-d4450169"; expected_function = 0xfe01;
    assert(spxcfg_copy() == SPXN_OK);
    reset(); fail = 1; expected_function = 0xfe01;
    assert(spxcfg_copy() == SPXN_EROM && spxcfg_private_state == 0);
    reset(); copy_select();
#ifdef SPXN_ROM_HELD
    spxn_rom_held = 1;
    assert(spxcfg_commit() == SPXN_EBADSTATE && calls == 2);
    assert(spxcfg_abandon() == SPXN_EBADSTATE && calls == 2);
    spxn_rom_held = 0;
#endif
    assert(spxcfg_copy() == SPXN_EBADSTATE && calls == 2);
    assert(spxcfg_find_section(0xffff) == SPXN_EINVAL && calls == 2);
    assert(spxcfg_create_section(0xffff) == SPXN_EINVAL && calls == 2);
    assert(spxcfg_get_string(64, out, sizeof out) == SPXN_EINVAL);
    assert(spxcfg_get_string(0, NULL, sizeof out) == SPXN_EINVAL);
    assert(spxcfg_get_string(0, out, 254) == SPXN_EINVAL);
    assert(spxcfg_set_string(64, "X") == SPXN_EINVAL);
    assert(spxcfg_set_string(0, NULL) == SPXN_EINVAL);
    assert(spxcfg_set_string(0, "") == SPXN_EINVAL);
    assert(spxcfg_set_string(0, too_long) == SPXN_EINVAL);
    assert(spxcfg_set_string(0, unterminated) == SPXN_EINVAL && calls == 2);
    expected_function = 0xfe0a; expected_a = 63;
    expected_de = (uint16_t)(uintptr_t)maximum;
    assert(spxcfg_set_string(63, maximum) == SPXN_OK);
    assert(spxcfg_get_string(63, out, sizeof out) == SPXN_OK);
    assert(!strcmp(out, "value") && reads == 1 && calls == 3);
    assert((uint8_t)out[255] == 0xa5);
    read_result = SPXN_EPROTO;
    assert(spxcfg_get_string(63, out, sizeof out) == SPXN_EPROTO && !out[0]);
    read_result = SPXCFG_ENOITEM;
    assert(spxcfg_get_string(63, out, sizeof out) == SPXCFG_ENOITEM && !out[0]);
    expected_function = 0xfe02; expected_de = 0x4321; fail = 1;
    assert(spxcfg_find_section(0x4321) == SPXN_EROM);
    assert(spxcfg_get_string(0, out, sizeof out) == SPXN_EBADSTATE);
    assert(spxcfg_set_string(0, "X") == SPXN_EBADSTATE);
    expected_function = 0xfe06; expected_de = 0x4321; fail = 0;
    assert(spxcfg_create_section(0x4321) == SPXN_OK);
    expected_function = 0xfe07; fail = 1;
    assert(spxcfg_commit() == SPXN_EROM && spxcfg_private_state == 3);
    assert(spxcfg_commit() == SPXN_EBADSTATE);
    assert(spxcfg_find_section(1) == SPXN_EBADSTATE);
    assert(spxcfg_create_section(1) == SPXN_EBADSTATE);
    assert(spxcfg_set_string(0, "X") == SPXN_EBADSTATE);
    expected_function = 0xfe0b;
    assert(spxcfg_abandon() == SPXN_EROM && spxcfg_private_state == 3);
    fail = 0; assert(spxcfg_abandon() == SPXN_OK && spxcfg_private_state == 0);
    for (i = 0; i < 2; ++i) {
        reset(); copy_select(); expected_function = i ? 0xfe0b : 0xfe07;
        assert((i ? spxcfg_abandon() : spxcfg_commit()) == SPXN_OK);
        assert(spxcfg_private_state == 0);
    }
    puts("Config: exact firmware gate, transaction ownership, bounded-reader seam and failures hold");
    return 0;
}
