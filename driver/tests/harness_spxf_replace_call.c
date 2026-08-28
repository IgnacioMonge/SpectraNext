#include "../spxf.h"

extern const char *atomic_target_arg;
extern const char *atomic_temp_arg;
extern const void *atomic_buf_arg;
extern uint16_t atomic_len_arg;

int16_t atomic_test_invoke(void)
{
    return spxf_replace_atomic(atomic_target_arg, atomic_temp_arg,
                               atomic_buf_arg, atomic_len_arg);
}
