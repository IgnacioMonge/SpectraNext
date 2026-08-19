/* Link-only target gate for the reusable target-only surfaces.
 *
 * Host tests exercise behavior. This tiny program forces z88dk/SDCC and
 * z80asm to compile and link the public stream, UDP, time and ROM seams with
 * their real calling conventions. It is never deployed or run.
 */

#include "../spxn_stream.h"
#include "../spxudp.h"
#include "../spxtime.h"

void spxn_send_idle(void)
{
}

void spxtime_idle(void)
{
}

int main(void)
{
    int16_t result = spxn_send_all(0, 0u, 0u);

    result = (int16_t)(result + spxudp_open(0));
    result = (int16_t)(result + spxtime_sntp(0));
    result = (int16_t)(result + spxn_rom_error());
    return (int)result;
}
