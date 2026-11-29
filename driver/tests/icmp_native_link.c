/* Classic-48K link fixture; a real application supplies its frame/UI hooks. */
#include "../spxicmp.h"

static const uint8_t target[4] = {192, 0, 2, 1};
static uint8_t scratch[SPXICMP_SCRATCH_SIZE];
static struct spxicmp_result result;
static const struct spxicmp_request request = {
    target, scratch, sizeof scratch, 0x1234u, 1u, 250u, &result
};

uint16_t spxicmp_ticks(void) { return *(volatile uint16_t *)23672u; }
void spxicmp_idle(void) { }

int main(void) { return spxicmp_ping(&request); }
