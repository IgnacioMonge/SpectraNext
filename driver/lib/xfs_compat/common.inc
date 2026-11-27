; Shared ROM constants, fixed RAM bindings and assembly validation.
SECTION code_user

EXTERN _spxn_regs
EXTERN _spxn_rom_hlcall
EXTERN _spxn_rom_ixcall
EXTERN _spxn_rom_error
EXTERN _spxn_rom_error_clear
EXTERN _spxn_rom_error_set
IFDEF SPXF_MOUNT_PROFILE_1_6
EXTERN _spxf_mount_profile_ready
ENDIF

defc ROM_OPENDIR  = $3EAE
defc ROM_OPEN     = $3EB1
defc ROM_UNLINK   = $3EB4
defc ROM_MKDIR    = $3EB7
defc ROM_CHMOD    = $3EC6
defc ROM_READ     = $3EC9
defc ROM_WRITE    = $3ECC
defc ROM_LSEEK    = $3ECF
defc ROM_VCLOSE   = $3ED2
defc ROM_READDIR  = $3ED8
defc ROM_CLOSEDIR = $3EDB
defc ROM_GETCWD   = $3EE1
defc ROM_RENAME   = $3EE4
defc ROM_SETMOUNTPOINT = $3EE7
; Hardware proof binds OPEN to the complete 16-bit flag word in DE
; (docs/status.md). O_RDONLY therefore travels as DE=$0001.
defc XFS_RDONLY_DE = $0001
defc XFS_WRITE_UPDATE_DE = $0002  ; O_WRONLY, no CREATE, no TRUNC
defc XFS_CREATE_DE = $0302       ; O_WRONLY | O_CREAT | O_TRUNC
defc XFS_WRITE_TRUNC_DE = $0202  ; O_WRONLY | O_TRUNC
defc XFS_CREATE_BC = $01B6       ; 0666
defc XFS_ERR_NAMETOOLONG = $15
defc XFS_ERR_EOF = $21
IFNDEF SPXN_XFS_STATE_BASE
    ERROR "define SPXN_XFS_STATE_BASE from the consumer memory map"
ENDIF
IFNDEF SPXN_XFS_DIR_SCRATCH
    ERROR "define SPXN_XFS_DIR_SCRATCH from the consumer memory map"
ENDIF
defc XFS_DIR_SCRATCH = SPXN_XFS_DIR_SCRATCH ; full 256-byte READDIR area
; A consumer may intentionally place live bytes inside the 256-byte scratch
; when no disjoint block exists.  Define all three values to make every public
; scratch-using operation preserve that live subrange.  A zero size emits no
; guard code.
IFNDEF SPXN_XFS_SCRATCH_PRESERVE_BASE
    defc SPXN_XFS_SCRATCH_PRESERVE_BASE = 0
ENDIF
IFNDEF SPXN_XFS_SCRATCH_PRESERVE_SIZE
    ERROR "define SPXN_XFS_SCRATCH_PRESERVE_SIZE (zero when scratch is disjoint)"
ENDIF
IFNDEF SPXN_XFS_SCRATCH_PRESERVE_BACKUP
    defc SPXN_XFS_SCRATCH_PRESERVE_BACKUP = 0
ENDIF
; Fail assembly before a consumer can bind the adapter to wrapped, ROM-window
; or mutually overlapping storage.  The preserve source is intentionally a
; live subrange of scratch; its backup must be outside scratch and adapter state.
IF SPXN_XFS_STATE_BASE < $4000
    ERROR "SPXN_XFS_STATE_BASE must be writable Spectrum RAM"
ENDIF
IF SPXN_XFS_STATE_BASE + 20 > $10000
    ERROR "SPXN_XFS_STATE_BASE range wraps past RAM"
ENDIF
IF SPXN_XFS_DIR_SCRATCH < $4000
    ERROR "SPXN_XFS_DIR_SCRATCH must be writable Spectrum RAM"
ENDIF
IF SPXN_XFS_DIR_SCRATCH + 256 > $10000
    ERROR "SPXN_XFS_DIR_SCRATCH range wraps past RAM"
ENDIF
IF SPXN_XFS_STATE_BASE < SPXN_XFS_DIR_SCRATCH + 256
IF SPXN_XFS_DIR_SCRATCH < SPXN_XFS_STATE_BASE + 20
    ERROR "XFS state and directory scratch overlap"
ENDIF
ENDIF
IF SPXN_XFS_SCRATCH_PRESERVE_SIZE
IF SPXN_XFS_SCRATCH_PRESERVE_BASE < SPXN_XFS_DIR_SCRATCH
    ERROR "XFS preserve source must start inside directory scratch"
ENDIF
IF SPXN_XFS_SCRATCH_PRESERVE_BASE + SPXN_XFS_SCRATCH_PRESERVE_SIZE > SPXN_XFS_DIR_SCRATCH + 256
    ERROR "XFS preserve source must fit inside directory scratch"
ENDIF
IF SPXN_XFS_SCRATCH_PRESERVE_BACKUP < $4000
    ERROR "XFS preserve backup must be writable Spectrum RAM"
ENDIF
IF SPXN_XFS_SCRATCH_PRESERVE_BACKUP + SPXN_XFS_SCRATCH_PRESERVE_SIZE > $10000
    ERROR "XFS preserve backup range wraps past RAM"
ENDIF
IF SPXN_XFS_SCRATCH_PRESERVE_BACKUP < SPXN_XFS_DIR_SCRATCH + 256
IF SPXN_XFS_DIR_SCRATCH < SPXN_XFS_SCRATCH_PRESERVE_BACKUP + SPXN_XFS_SCRATCH_PRESERVE_SIZE
    ERROR "XFS preserve backup overlaps directory scratch"
ENDIF
ENDIF
IF SPXN_XFS_SCRATCH_PRESERVE_BACKUP < SPXN_XFS_STATE_BASE + 20
IF SPXN_XFS_STATE_BASE < SPXN_XFS_SCRATCH_PRESERVE_BACKUP + SPXN_XFS_SCRATCH_PRESERVE_SIZE
    ERROR "XFS preserve backup overlaps adapter state"
ENDIF
ENDIF
ENDIF
defc KIND_FILE   = 1
defc KIND_DIR    = 2
; Optional size gates, all off by default (full adapter, unchanged bytes):
; SPXN_XFS_NO_REPLACE drops esx_freplace, SPXN_XFS_NO_DIR opendir/readdir,
; SPXN_XFS_NO_CREATE fcreate, SPXN_XFS_NO_UPDATE fopen_update/fseek_end and
; SPXN_XFS_NO_COMMIT commit. Replace scans directories and may create.
IFNDEF SPXN_XFS_NO_REPLACE
IFDEF SPXN_XFS_NO_DIR
    ERROR "SPXN_XFS_NO_DIR requires SPXN_XFS_NO_REPLACE"
ENDIF
IFDEF SPXN_XFS_NO_CREATE
    ERROR "SPXN_XFS_NO_CREATE requires SPXN_XFS_NO_REPLACE"
ENDIF
ENDIF
IFDEF SPXN_XFS_KEEP_HANDLES
    defc KIND_BORROWED = 3

; Idempotent cleanup also reaches owned descriptors hidden by a failed OPEN.
ENDIF
defc _esx_handle = SPXN_XFS_STATE_BASE
defc _esx_buf    = SPXN_XFS_STATE_BASE + 1
defc _esx_count  = SPXN_XFS_STATE_BASE + 3
defc _esx_result = SPXN_XFS_STATE_BASE + 5
defc active_path = SPXN_XFS_STATE_BASE + 7
defc replace_path = SPXN_XFS_STATE_BASE + 9
defc active_fd   = SPXN_XFS_STATE_BASE + 11
defc active_kind = SPXN_XFS_STATE_BASE + 12
defc active_mode = SPXN_XFS_STATE_BASE + 13
defc replace_name = SPXN_XFS_STATE_BASE + 14
defc replace_slash = SPXN_XFS_STATE_BASE + 16
; Two bytes remain reserved so the consumer-owned state ABI does not move.
defc replace_reserved = SPXN_XFS_STATE_BASE + 18
defc _spxn_xfs_state_end = SPXN_XFS_STATE_BASE + 20
defc _spxn_xfs_dir_scratch = XFS_DIR_SCRATCH
defc _spxn_xfs_scratch_preserve_base = SPXN_XFS_SCRATCH_PRESERVE_BASE
defc _spxn_xfs_scratch_preserve_size = SPXN_XFS_SCRATCH_PRESERVE_SIZE
defc _spxn_xfs_scratch_preserve_backup = SPXN_XFS_SCRATCH_PRESERVE_BACKUP
