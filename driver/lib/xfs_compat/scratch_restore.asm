; Archive member: xfs_compat/scratch_restore. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
xfs_scratch_restore:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_scratch_restore
ENDIF
IF SPXN_XFS_SCRATCH_PRESERVE_SIZE
    push hl
    ld hl, SPXN_XFS_SCRATCH_PRESERVE_BACKUP
    ld de, SPXN_XFS_SCRATCH_PRESERVE_BASE
    ld bc, SPXN_XFS_SCRATCH_PRESERVE_SIZE
    ldir
    pop hl
ENDIF
    ret
