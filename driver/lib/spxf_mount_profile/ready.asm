; Archive member: spxf_mount_profile/ready. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
SECTION bss_user
_spxf_mount_profile_ready: defb 0
PUBLIC _spxf_mount_profile_ready
