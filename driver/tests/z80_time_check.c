/* Link-only gate for the standalone DNS + UDP + SNTP composition. */

#include "../spxtime.h"

void spxtime_idle(void)
{
}

int main(void)
{
    return (int)spxtime_sntp(0);
}
