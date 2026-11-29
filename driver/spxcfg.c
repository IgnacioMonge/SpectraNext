/* Direct-source entry; archive builds compile individual operations. */
#define SPXCFG_AGGREGATE
#include "lib/spxcfg/spxcfg_state.c"
#include "lib/spxcfg/spxcfg_call.c"
#include "lib/spxcfg/spxcfg_copy.c"
#include "lib/spxcfg/spxcfg_find_section.c"
#include "lib/spxcfg/spxcfg_create_section.c"
#include "lib/spxcfg/spxcfg_get_string.c"
#include "lib/spxcfg/spxcfg_set_string.c"
#include "lib/spxcfg/spxcfg_commit.c"
#include "lib/spxcfg/spxcfg_abandon.c"
