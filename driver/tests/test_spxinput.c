#include <assert.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include "../spxinfo.h"
#include "../spxinput.h"
#include "fake_rom.h"

static const char *version;
static struct spxinput_expander expander;
static uint8_t action;

int16_t spxinfo_version_present(char *out)
{
    if (!version) return SPXN_ENOTSUP;
    strcpy(out, version);
    return SPXN_OK;
}

static void answer(void *unused)
{
    (void)unused;
    assert(expander.state == action);
    expander.state = 3;
    expander.progress = 78;
}

int main(void)
{
    struct rom_step step = {0};
    struct spxinput_gamepad pad;
    assert(sizeof pad == 8 && offsetof(struct spxinput_gamepad, vendor_id) == 4);
    assert(sizeof expander == 2);
    fake_rom_reset(0);
    assert(spxinput_gamepad(&pad) == SPXN_ENOTSUP);
    assert(spxinput_gamepad(NULL) == SPXN_EINVAL);
    assert(!spxinfo_has_beta2());
    fake_rom_reset(1);
    step.addr = ROM_SPECTRANEXT;
    step.check_hl = step.check_a = 1;
    step.want_a = 14;
    step.want_hl = (uint16_t)(uintptr_t)&pad;
    fake_rom_expect(step);
    assert(spxinput_gamepad(&pad) == SPXN_OK && fake_rom_drained());
    version = "1.5-540277fd";
    assert(spxinput_expander(1, &expander) == SPXN_ENOTSUP);
    version = "2.0-unknown";
    assert(spxinput_expander(1, &expander) == SPXN_ENOTSUP);
    version = "2.1-unknown";
    assert(!spxinfo_has_beta2());
    version = "2.0-cba36a12";
    assert(spxinfo_has_beta2());
    version = "2.1-9ba5a90d";
    assert(spxinfo_has_beta2());
    version = "2.1-981cb29b";
    assert(spxinfo_has_beta2());
    version = "2.1-d4450169";
    assert(spxinfo_has_beta2());
    version = "2.0-79607872";
    assert(spxinput_expander(2, &expander) == SPXN_EINVAL);
    assert(spxinput_expander(1, NULL) == SPXN_EINVAL);
    step.want_hl = (uint16_t)(uintptr_t)&expander;
    step.want_a = 23;
    step.fill = answer;
    for (action = 0; action <= 1; ++action) {
        fake_rom_expect(step);
        assert(spxinput_expander(action, &expander) == SPXN_OK);
        assert(expander.state == 3 && expander.progress == 78 && fake_rom_drained());
    }
    step.carry = 1;
    step.fill = NULL;
    fake_rom_expect(step);
    assert(spxinput_expander(0, &expander) == SPXN_EROM && fake_rom_drained());
    puts("Gamepad, expander actions and firmware selection: PASS");
    return 0;
}
