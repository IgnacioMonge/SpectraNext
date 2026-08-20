/* Live JSONPath controller-engine proof using local XFS slot 0. */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "spxengine.h"
#include "spxf.h"
#include "spxn.h"
#include "spxn_rom.h"

#define INPUT_PATH  "engine-in.json"
#define INPUT_SPEC  "0:" INPUT_PATH
#define OUTPUT_PATH "engine-out.bin"

static const char input_json[] = "{\"answer\":42}";
static const char operation[] = "jsonpath $.answer";
static const uint8_t expected[] = {
    2u, 0u, '1', 0u,       /* one match */
    3u, 0u, '4', '2', 0u  /* scalar value "42" */
};
static uint8_t result_buf[16];

static int fail(const char *stage, int16_t result)
{
    printf("FAIL %s %d ROM %u\n", stage, result,
           (unsigned)spxn_rom_error());
    spxf_close_all();
    return 1;
}

int main(void)
{
    int16_t fd;
    int16_t result;

    printf("SPXENGINE PROOF\n");
    if (spxn_rom_detect() != 1) return fail("DETECT", SPXN_ENOTSUP);
    printf("OK DETECT\n");

    result = spxf_select_slot(0u);
    if (result != SPXN_OK) return fail("SELECT", result);

    (void)spxf_unlink(INPUT_PATH);
    (void)spxf_unlink(OUTPUT_PATH);

    fd = spxf_open(INPUT_PATH, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC, 0u);
    if (fd < 0) return fail("INPUT OPEN", fd);
    result = spxf_write((uint8_t)fd, input_json,
                        (uint16_t)(sizeof input_json - 1u));
    if (result != (int16_t)(sizeof input_json - 1u))
        return fail("INPUT WRITE", result);
    result = spxf_close((uint8_t)fd);
    if (result != SPXN_OK) return fail("INPUT CLOSE", result);
    printf("OK INPUT\n");

    result = spxengine_call(INPUT_SPEC, OUTPUT_PATH, operation);
    if (result != SPXN_OK) return fail("ENGINE", result);
    printf("OK ENGINE\n");

    fd = spxf_open(OUTPUT_PATH, SPXF_RDONLY, 0u);
    if (fd < 0) return fail("OUTPUT OPEN", fd);
    result = spxf_read((uint8_t)fd, result_buf, sizeof result_buf);
    if (result != (int16_t)sizeof expected)
        return fail("OUTPUT READ", result);
    if (memcmp(result_buf, expected, sizeof expected) != 0)
        return fail("OUTPUT DATA", SPXN_EPROTO);
    result = spxf_close((uint8_t)fd);
    if (result != SPXN_OK) return fail("OUTPUT CLOSE", result);
    printf("OK OUTPUT 42\n");

    (void)spxf_unlink(INPUT_PATH);
    (void)spxf_unlink(OUTPUT_PATH);
    printf("PASS\n");
    return 0;
}
