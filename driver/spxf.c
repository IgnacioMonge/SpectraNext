/* Spectranext storage backend — parameter marshalling and handle care.
 *
 * Thin on purpose: the ROM does the filesystem work, and everything here
 * exists because the register conventions are not uniform (docs/storage.md)
 * and because handles have to be tracked to be closed.
 */

/* Direct-source compatibility: archive builds compile the members separately. */
#define SPXF_AGGREGATE
#include "lib/spxf/spxf_open_handles_data.c"
#include "lib/spxf/spxf_open_kinds_data.c"
#include "lib/spxf/spxf_open_count_data.c"
#include "lib/spxf/spxf_path_bad.c"
#include "lib/spxf/spxf_remember.c"
#include "lib/spxf/spxf_forget.c"
#include "lib/spxf/spxf_open_count.c"
#include "lib/spxf/spxf_select_slot.c"
#include "lib/spxf/spxf_open_words.c"
#include "lib/spxf/spxf_has_kind.c"
#include "lib/spxf/spxf_open_raw.c"
#include "lib/spxf/spxf_open.c"
#ifdef SPXF_ENABLE_LONG_OPEN
#include "lib/spxf/spxf_open_long.c"
#endif
#include "lib/spxf/spxf_read.c"
#include "lib/spxf/spxf_write.c"
#include "lib/spxf/spxf_seek.c"
#include "lib/spxf/spxf_close.c"
#include "lib/spxf/spxf_close_all.c"
#include "lib/spxf/spxf_prime_mount.c"
#include "lib/spxf/spxf_path_ixcall.c"
#include "lib/spxf/spxf_unlink.c"
#include "lib/spxf/spxf_mkdir.c"
#include "lib/spxf/spxf_rmdir.c"
#include "lib/spxf/spxf_rename.c"
#include "lib/spxf/spxf_commit.c"
#include "lib/spxf/spxf_stat.c"
#include "lib/spxf/spxf_opendir.c"
#include "lib/spxf/spxf_readdir.c"
#include "lib/spxf/spxf_dirpos.c"
#include "lib/spxf/spxf_telldir.c"
#include "lib/spxf/spxf_seekdir.c"
#include "lib/spxf/spxf_closedir.c"
