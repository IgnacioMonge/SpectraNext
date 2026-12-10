/* Direct-source programs historically link only spxengine.c and the ROM
   bridge. Give that translation unit private copies of the two small
   firmware-selection routines. Archive callers share individual members. */
#ifndef SPXN_HOST
#define spxinfo_engine_command spxengine_direct_command
#define spxinfo_version_present spxengine_direct_version
#define spxinfo_reviewed_2x spxengine_direct_reviewed_2x
#include "lib/spxinfo/spxinfo_reviewed_2x.c"
#include "lib/spxinfo/spxinfo_version_present.c"
#include "lib/spxinfo/spxinfo_engine_command.c"
#endif
#include "lib/spxengine/spxengine_error.c"
#include "lib/spxengine/spxengine_validate.c"
#include "lib/spxengine/spxengine_call.c"
