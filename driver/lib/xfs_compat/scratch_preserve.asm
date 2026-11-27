; Archive member: xfs_compat/scratch_preserve. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
xfs_scratch_preserve:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_scratch_preserve
ENDIF
IF SPXN_XFS_SCRATCH_PRESERVE_SIZE
    ld hl, SPXN_XFS_SCRATCH_PRESERVE_BASE
    ld de, SPXN_XFS_SCRATCH_PRESERVE_BACKUP
    ld bc, SPXN_XFS_SCRATCH_PRESERVE_SIZE
    ldir
ENDIF
    ret
