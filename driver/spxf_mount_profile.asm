; Optional XFS mount-saving profile. The reviewed 1.6 and 2.0 layouts match.
; Compare executable prerequisites, never a controller version string. Unknown
; layouts retain the conservative primer. No vendor firmware blob is embedded.
INCLUDE "lib/spxf_mount_profile/common.inc"

PUBLIC _spxf_mount_profile_init
PUBLIC _spxf_mount_profile_ready

IFNDEF SPXN_AGGREGATE
defc SPXN_AGGREGATE=1
ENDIF
INCLUDE "lib/spxf_mount_profile/init.asm"
INCLUDE "lib/spxf_mount_profile/ready.asm"
