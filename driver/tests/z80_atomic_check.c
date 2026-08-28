/* Link-only gate for the standalone atomic replace helper. */

#include "../spxf.h"

#ifdef SPXF_ATOMIC_BASELINE

int main(void)
{
    return 0;
}

#else

int main(void)
{
    return (int)spxf_replace_atomic(0, 0, 0, 0u);
}

#endif
