#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#endif

#include "../spxengine.h"
#include "fake_rom.h"

static uint8_t beta2;

int16_t spxinfo_engine_command(void)
{
    return spxn_rom_detect() == 1 ? (beta2 ? 22 : 6) : SPXN_ENOTSUP;
}

static const char input[] = "0:input.json";
static const char output[] = "output.bin";
static const char operation[] = "jsonpath $.answer";

static struct rom_step engine_step(uint8_t carry, uint8_t out_a)
{
    struct rom_step s = { 0 };

    s.addr = ROM_SPECTRANEXT;
    s.check_a = 1u;
    s.want_a = 6u;
    s.check_hl = 1u;
    s.want_hl = (uint16_t)(uintptr_t)input;
    s.check_de = 1u;
    s.want_de = (uint16_t)(uintptr_t)output;
    s.check_bc = 1u;
    s.want_bc = (uint16_t)(uintptr_t)operation;
    s.carry = carry;
    s.out_a = out_a;
    return s;
}

static void test_exact_register_contract(void)
{
    fake_rom_reset(1);
    fake_rom_expect(engine_step(0u, 0u));
    assert(spxengine_call(input, output, operation) == SPXN_OK);
    assert(fake_rom_drained());
}

static void test_local_guards(void)
{
    static char long_input[SPXENGINE_INPUT_CAPACITY + 1u];
    static char long_output[SPXENGINE_OUTPUT_CAPACITY + 1u];
    static char long_operation[SPXENGINE_OPERATION_CAPACITY + 1u];

    memset(long_input, 'a', sizeof long_input);
    memset(long_output, 'b', sizeof long_output);
    memset(long_operation, 'c', sizeof long_operation);
    long_input[sizeof long_input - 1u] = '\0';
    long_output[sizeof long_output - 1u] = '\0';
    long_operation[sizeof long_operation - 1u] = '\0';

    fake_rom_reset(1);
    assert(spxengine_call(0, output, operation) == SPXN_EINVAL);
    assert(spxengine_call(input, 0, operation) == SPXN_EINVAL);
    assert(spxengine_call(input, output, 0) == SPXN_EINVAL);
    assert(spxengine_call("", output, operation) == SPXN_EINVAL);
    assert(spxengine_call("4:input.json", output, operation) == SPXN_EINVAL);
    assert(spxengine_call("0:", output, operation) == SPXN_EINVAL);
    assert(spxengine_call(input, "0:output.bin", operation) == SPXN_EINVAL);
    assert(spxengine_call(input, output, "") == SPXN_EINVAL);
    assert(spxengine_call(long_input, output, operation) == SPXN_EINVAL);
    assert(spxengine_call(input, long_output, operation) == SPXN_EINVAL);
    assert(spxengine_call(input, output, long_operation) == SPXN_EINVAL);
    assert(fake_rom_position() == 0);

    fake_rom_reset(0);
    assert(spxengine_call(input, output, operation) == SPXN_ENOTSUP);
    assert(fake_rom_position() == 0);
}

static void test_error_translation(void)
{
    static const int16_t expected[] = {
        SPXENGINE_EENGINE, SPXENGINE_EIO, SPXENGINE_EJSON,
        SPXENGINE_EJSONPATH, SPXENGINE_ENONSCALAR, SPXENGINE_EARGV
    };
    uint8_t i;

    for (i = 0u; i < 6u; i++) {
        uint8_t raw = (uint8_t)(0xFFu - i);
        fake_rom_reset(1);
        fake_rom_expect(engine_step(1u, raw));
        assert(spxengine_call(input, output, operation) == expected[i]);
        assert(spxn_rom_error() == raw);
        assert(fake_rom_drained());
    }

    fake_rom_reset(1);
    fake_rom_expect(engine_step(1u, 0xF9u));
    assert(spxengine_call(input, output, operation) == SPXENGINE_EREMOTE);
    assert(spxn_rom_error() == 0xF9u);
    assert(fake_rom_drained());
}

static void test_extended_input(void)
{
    char extended[SPXENGINE_INPUT_CAPACITY];
    struct rom_step s = { 0 };

    memset(extended, 'a', sizeof extended);
    extended[sizeof extended - 1u] = '\0';
    fake_rom_reset(1);
    assert(spxengine_call(extended, output, operation) == SPXN_EINVAL);
    assert(fake_rom_position() == 0);
    beta2 = 1u;
    s.addr = ROM_SPECTRANEXT;
    s.check_a = 1u;
    s.want_a = 22u;
    s.check_hl = 1u;
    s.want_hl = (uint16_t)(uintptr_t)extended;
    fake_rom_expect(s);
    assert(spxengine_call(extended, output, operation) == SPXN_OK);
    assert(fake_rom_drained());
    beta2 = 0u;
}

static void test_legacy_input_boundary(void)
{
#ifdef _WIN32
    SYSTEM_INFO info;
    DWORD previous;
    char *pages;
    char *bounded;

    GetSystemInfo(&info);
    pages = VirtualAlloc(0, info.dwPageSize * 2u,
                         MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    assert(pages);
    assert(VirtualProtect(pages + info.dwPageSize, info.dwPageSize,
                          PAGE_NOACCESS, &previous));
    bounded = pages + info.dwPageSize - SPXENGINE_LEGACY_INPUT_CAPACITY;
    memset(bounded, 'x', SPXENGINE_LEGACY_INPUT_CAPACITY);
    fake_rom_reset(1);
    assert(spxengine_call(bounded, output, operation) == SPXN_EINVAL);
    assert(fake_rom_position() == 0);
    assert(VirtualFree(pages, 0, MEM_RELEASE));
#endif
}

/* A prefix-less input uses the current slot; rm accepts nothing else. The
   file engines report -3 for bad arguments, not JSON. */
static void call_once(const char *in, const char *op, uint8_t carry,
                      uint8_t raw, int16_t want)
{
    struct rom_step s = { 0 };

    fake_rom_reset(1);
    s.addr = ROM_SPECTRANEXT;
    s.check_hl = 1u;
    s.want_hl = (uint16_t)(uintptr_t)in;
    s.check_bc = 1u;
    s.want_bc = (uint16_t)(uintptr_t)op;
    s.carry = carry;
    s.out_a = raw;
    fake_rom_expect(s);
    assert(spxengine_call(in, output, op) == want);
    if (carry) assert(spxn_rom_error() == raw);
    assert(fake_rom_drained());
}

static void test_file_engines_and_vendor_argv(void)
{
    static const char plain[] = "input.json";
    static const char rm[] = "rm";
    static const char cp[] = "cp 0 16";
    static const char lz4[] = "lz4";
    /* Argument strings from the vendor engine-local self-test. */
    static const char jsonpath[] = "jsonpath '$[*][\"id\",\"title\"]'";
    static const char xpath[] = "xpath '//a/text()' '//a/@href'";

    call_once(plain, rm, 0u, 0u, SPXN_OK);
    call_once(input, cp, 1u, 0xFDu, SPXENGINE_EARGV);
    call_once(input, lz4, 1u, 0xFDu, SPXENGINE_EARGV);
    call_once(input, jsonpath, 0u, 0u, SPXN_OK);
    call_once(input, jsonpath, 1u, 0xFDu, SPXENGINE_EJSON);
    call_once(input, xpath, 0u, 0u, SPXN_OK);
    call_once(input, "zip list", 0u, 0u, SPXN_OK);
    call_once(input, "zip extract 'game.tap'", 1u, 0xFDu, SPXENGINE_EARCHIVE);
    call_once(input, "  'zip' list", 1u, 0xF8u, SPXENGINE_ERATELIMIT);
    call_once(input, "z\"ip\" list", 1u, 0xFDu, SPXENGINE_EARCHIVE);
    call_once(input, "  'cp' 0 16", 1u, 0xFDu, SPXENGINE_EARGV);
    call_once(input, "zip list", 1u, 0xFFu, SPXENGINE_EENGINE);
    call_once(input, SPXENGINE_IMAGE_SCR, 0u, 0u, SPXN_OK);
    call_once(input, SPXENGINE_IMAGE_SCR, 1u, 0xFFu, SPXENGINE_EENGINE);
    call_once(input, "im'age' invalid", 1u, 0xFDu, SPXENGINE_EARGV);
    call_once(input, "images invalid", 1u, 0xFDu, SPXENGINE_EJSON);
}

int main(void)
{
    test_exact_register_contract();
    test_file_engines_and_vendor_argv();
    test_local_guards();
    test_error_translation();
    test_extended_input();
    test_legacy_input_boundary();
    puts("all controller engine rules hold");
    return 0;
}
