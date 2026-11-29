/* CPU fixture enters the ordinary public C getter, not an alternate helper. */
#include "../spxcfg.h"
extern uint8_t spxcfg_private_state;
int16_t spxcfg_private_call(uint16_t function)
{
    *(volatile uint16_t *)0x9310u = function;
    return SPXN_OK;
}
int16_t spxcfg_test_read(void)
{
    spxcfg_private_state = 2u;
    if (*(volatile uint8_t *)0x9204u)
        return spxcfg_set_string(*(volatile uint8_t *)0x9200u,
                                (char *)*(volatile uint16_t *)0x9201u);
    return spxcfg_get_string(*(volatile uint8_t *)0x9200u,
                            (char *)*(volatile uint16_t *)0x9201u, 255u);
}
