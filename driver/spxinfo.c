/* Spectranext controller diagnostics through SPECTRANEXT operations 7, 15
   and 21. */

/* Direct-source compatibility: archive builds compile the members separately. */
#include "lib/spxinfo/spxinfo_read.c"
#ifndef SPXINFO_STRING_ONLY
#include "lib/spxinfo/spxinfo_version_present.c"
#include "lib/spxinfo/spxinfo_version.c"
#include "lib/spxinfo/spxinfo_reviewed_2x.c"
#include "lib/spxinfo/spxinfo_engine_command.c"
#endif
#include "lib/spxinfo/spxinfo_has_beta2.c"
#include "lib/spxinfo/spxinfo_string.c"
