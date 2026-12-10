/* Controller input on the Spectranext cartridge. Foreground controller calls
   use channel 0. Keep output buffers and the stack in Spectrum RAM ($4000+). */
#ifndef SPXINPUT_H
#define SPXINPUT_H

#include "spxn.h"

#define SPXINPUT_RIGHT 0x01u
#define SPXINPUT_LEFT  0x02u
#define SPXINPUT_DOWN  0x04u
#define SPXINPUT_UP    0x08u
#define SPXINPUT_FIRE1 0x10u
#define SPXINPUT_FIRE2 0x20u
#define SPXINPUT_FIRE3 0x40u
#define SPXINPUT_START 0x80u

/* Raw port $001F. Use after enabling/detecting Kempston. On firmware 1.5
   mask with 0x1f. All connected controllers share this logical input. */
uint8_t spxinput_kempston(void);

struct spxinput_gamepad {
    uint8_t state, enabled, kempston, detail;
    uint16_t vendor_id, product_id;
};

/* Operation 14, supported by stable 1.5 and beta 2.0. USB state 1 waiting,
   2 detected, 3 unsupported, 4 device mode. detail is firmware-specific. */
int16_t spxinput_gamepad(struct spxinput_gamepad *out) SPXN_FASTCALL;

#define SPXINPUT_EXPANDER_POLL  0u
#define SPXINPUT_EXPANDER_START 1u
#define SPXINPUT_EXPANDER_UPDATING 3u
struct spxinput_expander { uint8_t state, progress; };

/* Operation 23 on reviewed 2.0 and 2.1 builds. POLL only reads status. START
   explicitly asks the firmware to install the accessory update. Poll while
   state is UPDATING. A successful call reports the firmware's actual state.
   Output is valid on success only. Older/unknown firmware returns ENOTSUP. */
int16_t spxinput_expander(uint8_t action, struct spxinput_expander *out) SPXN_CALLEE;

#endif
