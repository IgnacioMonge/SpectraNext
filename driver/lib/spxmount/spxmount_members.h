#ifndef SPXMOUNT_MEMBERS_H
#define SPXMOUNT_MEMBERS_H

#include "../../spxmount.h"
#include "../../spxmount_rom.h"
#include "../../spxn_rom.h"

#ifndef SPXN_HOST
#include <stddef.h>
typedef char spxmount_spec_must_be_10_bytes[
    sizeof(struct spxmount_spec) == 10u ? 1 : -1
];
typedef char spxmount_host_must_start_at_2[
    offsetof(struct spxmount_spec, host) == 2u ? 1 : -1
];
typedef char spxmount_path_must_start_at_4[
    offsetof(struct spxmount_spec, path) == 4u ? 1 : -1
];
typedef char spxmount_user_must_start_at_6[
    offsetof(struct spxmount_spec, user) == 6u ? 1 : -1
];
typedef char spxmount_password_must_start_at_8[
    offsetof(struct spxmount_spec, password) == 8u ? 1 : -1
];
#endif

#endif
