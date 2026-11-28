; Compact XFS compatibility seam for consumers with an established esx_* ABI.
; Keeps the compatibility globals and entry points, but all handles go through
; the Spectranext VFS jump table. READDIR returns only a NUL filename, so this
; adapter synthesizes the bounded short dirent expected by that ABI.


PUBLIC _esx_fopen
IFNDEF SPXN_XFS_NO_UPDATE
PUBLIC _esx_fopen_update
ENDIF
IFNDEF SPXN_XFS_NO_UPDATE
PUBLIC _esx_fseek_end
ENDIF
IFNDEF SPXN_XFS_NO_CREATE
PUBLIC _esx_fcreate
ENDIF
IFNDEF SPXN_XFS_NO_REPLACE
PUBLIC _esx_freplace
ENDIF
PUBLIC _esx_fopen_write_trunc
PUBLIC _esx_fread
PUBLIC _esx_fwrite
PUBLIC _esx_fclose
PUBLIC _esx_funlink
PUBLIC _esx_frename
IFNDEF SPXN_XFS_NO_DIR
PUBLIC _esx_opendir
ENDIF
IFNDEF SPXN_XFS_NO_DIR
PUBLIC _esx_readdir
ENDIF
PUBLIC _esx_mkdir
IFNDEF SPXN_XFS_NO_COMMIT
PUBLIC _esx_commit
ENDIF
PUBLIC _spxn_xfs_fseek
PUBLIC _spxn_xfs_init
PUBLIC _spxn_xfs_dir_scratch
PUBLIC _spxn_xfs_state_end

INCLUDE "../lib/xfs_compat/common.inc"

IFDEF SPXN_XFS_KEEP_HANDLES
    PUBLIC _spxn_xfs_open_keep
    PUBLIC _spxn_xfs_use_keep
    PUBLIC _spxn_xfs_release_keep
    PUBLIC _spxn_xfs_close_active
ENDIF

IFNDEF SPXN_AGGREGATE
defc SPXN_AGGREGATE=1
ENDIF
INCLUDE "../lib/xfs_compat/close_active.asm"
INCLUDE "../lib/xfs_compat/open_keep.asm"
INCLUDE "../lib/xfs_compat/use_keep.asm"
INCLUDE "../lib/xfs_compat/release_keep.asm"
INCLUDE "../lib/xfs_compat/fopen.asm"
INCLUDE "../lib/xfs_compat/fcreate.asm"
INCLUDE "../lib/xfs_compat/fopen_update.asm"
INCLUDE "../lib/xfs_compat/freplace.asm"
INCLUDE "../lib/xfs_compat/fopen_write_trunc.asm"
INCLUDE "../lib/xfs_compat/open.asm"
INCLUDE "../lib/xfs_compat/open_selected.asm"
INCLUDE "../lib/xfs_compat/open_fail.asm"
INCLUDE "../lib/xfs_compat/fread.asm"
INCLUDE "../lib/xfs_compat/io_fail.asm"
INCLUDE "../lib/xfs_compat/fwrite.asm"
INCLUDE "../lib/xfs_compat/fclose.asm"
INCLUDE "../lib/xfs_compat/open_restore_fail.asm"
INCLUDE "../lib/xfs_compat/close_fail.asm"
INCLUDE "../lib/xfs_compat/prime_mount.asm"
INCLUDE "../lib/xfs_compat/funlink.asm"
INCLUDE "../lib/xfs_compat/unlink_close_fail.asm"
INCLUDE "../lib/xfs_compat/frename.asm"
INCLUDE "../lib/xfs_compat/mkdir.asm"
INCLUDE "../lib/xfs_compat/mkdir_selected.asm"
INCLUDE "../lib/xfs_compat/commit.asm"
INCLUDE "../lib/xfs_compat/path_result.asm"
INCLUDE "../lib/xfs_compat/unlink_fail.asm"
INCLUDE "../lib/xfs_compat/fseek.asm"
INCLUDE "../lib/xfs_compat/opendir.asm"
INCLUDE "../lib/xfs_compat/opendir_selected.asm"
INCLUDE "../lib/xfs_compat/readdir.asm"
INCLUDE "../lib/xfs_compat/readdir_fail.asm"
INCLUDE "../lib/xfs_compat/fseek_end.asm"
INCLUDE "../lib/xfs_compat/select_slot0.asm"
INCLUDE "../lib/xfs_compat/bindings.asm"
INCLUDE "../lib/xfs_compat/init.asm"
INCLUDE "../lib/xfs_compat/publish_handle.asm"
INCLUDE "../lib/xfs_compat/scratch_preserve.asm"
INCLUDE "../lib/xfs_compat/scratch_restore.asm"
INCLUDE "../lib/xfs_compat/validate_path.asm"
xfs_adapter_code_end:
