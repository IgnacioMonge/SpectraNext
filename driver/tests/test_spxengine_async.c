#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../spxengine_async.h"
#include "fake_rom.h"

static int16_t next_result;
static unsigned sends, polls;
static uint8_t last_selector;

int16_t spxinfo_engine_command(void)
{
    return spxn_rom_detect() == 1 ? 6 : SPXN_ENOTSUP;
}

int16_t spxengine_async_detect(void)
{
    return spxn_rom_detect();
}

int16_t spxengine_async_rom(uint8_t submit)
{
    last_selector = submit;
    if (submit & 1u) ++sends;
    else ++polls;
    return next_result;
}

int main(void)
{
    char operation[32] = "'zip' list";
    char overlong[257];
    unsigned before;

    fake_rom_reset(1);
    assert(spxengine_result() == SPXN_EBADSTATE);
    assert(polls == 0u);
    memset(overlong, 'x', sizeof overlong);
    assert(spxengine_async(0, "out", "cp") == SPXN_EINVAL);
    assert(spxengine_async("0:in", "1:out", "cp") == SPXN_EINVAL);
    assert(spxengine_async("0:in", "out", overlong) == SPXN_EINVAL);
    assert(sends == 0u);
    fake_rom_reset(0);
    assert(spxengine_async("in", "out", "cp") == SPXN_ENOTSUP);
    assert(sends == 0u);
    fake_rom_reset(1);

    next_result = SPXN_ENOTSUP;
    assert(spxengine_async("in", "out", "cp") == SPXN_ENOTSUP);
    assert(spxengine_result() == SPXN_EBADSTATE);
    next_result = SPXN_OK;
    assert(spxengine_async("0:in", "out", operation) == SPXN_OK);
    assert(spxn_regs.hl == (uint16_t)(uintptr_t)"0:in");
    strcpy(operation, "cp");  /* caller storage is free immediately */
    before = sends;
    assert(spxengine_async("in", "out", "cp") == SPXN_EBADSTATE);
    assert(sends == before);
    assert(spxengine_result() == SPXENGINE_PENDING);
    next_result = SPXN_ENOTSUP;
    assert(spxengine_result() == SPXN_ENOTSUP);
    assert(spxengine_async("in", "out", "cp") == SPXN_EBADSTATE);
    next_result = 0x1FD;
    assert(spxengine_result() == SPXENGINE_EARCHIVE);
    assert(spxn_rom_error() == 0xFDu);
    before = polls;
    assert(spxengine_result() == SPXENGINE_EARCHIVE);
    assert(polls == before);
    next_result = SPXN_EBADSTATE;
    assert(spxengine_async("in", "out", "cp") == SPXN_EBADSTATE);
    assert(spxengine_result() == SPXENGINE_EARCHIVE);

    next_result = 0;
    assert(spxengine_async("in", "out", "cp 0 8") == SPXN_OK);
    next_result = 0x1FD;
    assert(spxengine_result() == SPXENGINE_EARGV);
    next_result = 0;
    strcpy(operation, "image invalid");
    assert(spxengine_async("in", "out", operation) == SPXN_OK);
    strcpy(operation, "json");
    next_result = 0x1FD;
    assert(spxengine_result() == SPXENGINE_EARGV);
    assert(spxn_rom_error() == 0xFDu);
    next_result = 0;
    assert(spxengine_async("in", "out", SPXENGINE_IMAGE_SCR) == SPXN_OK);
    next_result = 0x1FF;
    assert(spxengine_result() == SPXENGINE_EENGINE);
    next_result = 0;
    assert(spxengine_async("in", "out", "jsonpath $.x") == SPXN_OK);
    next_result = 0x1F8;
    assert(spxengine_result() == SPXENGINE_ERATELIMIT);
    assert(spxn_rom_error() == 0xF8u);
    next_result = 0;
    assert(spxengine_async("in", "out", "cp") == SPXN_OK);
    next_result = 1;
    assert(spxengine_result() == SPXENGINE_DONE);
    before = polls;
    assert(spxengine_result() == SPXENGINE_DONE);
    assert(polls == before);

    assert(spxengine_result_on(2u) == SPXN_EINVAL);
    assert(spxengine_async_on(2u, "in", "out", "cp") == SPXN_EINVAL);
    assert(spxengine_result_on(0u) == SPXN_EBADSTATE);
    next_result = SPXN_OK;
    assert(spxengine_async_on(0u, "in", "out", "zip list") == SPXN_OK);
    assert(last_selector == 3u);
    assert(spxengine_async("in", "out", "cp") == SPXN_OK);
    assert(last_selector == 1u);
    assert(spxengine_async_on(0u, "in", "out", "cp") == SPXN_EBADSTATE);
    assert(spxengine_result_on(0u) == SPXENGINE_PENDING);
    assert(last_selector == 2u);
    next_result = 0x1FD;
    assert(spxengine_result() == SPXENGINE_EARGV);
    assert(last_selector == 0u);
    assert(spxengine_result_on(0u) == SPXENGINE_EARCHIVE);
    assert(last_selector == 2u);
    before = polls;
    assert(spxengine_result() == SPXENGINE_EARGV);
    assert(spxengine_result_on(0u) == SPXENGINE_EARCHIVE);
    assert(polls == before);
    puts("async engine state, cached replies and error ownership: PASS");
    return 0;
}
