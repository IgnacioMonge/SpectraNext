IFNDEF INSTALL_PACKAGE_SIZE
    defc INSTALL_PACKAGE_SIZE = 0
ENDIF
IFNDEF INSTALL_PACKAGE_CRC
    defc INSTALL_PACKAGE_CRC = 0
ENDIF
IF INSTALL_PACKAGE_SIZE > $9500
    ERROR "SPXI package exceeds COPY_BUFFER staging RAM"
ENDIF

defc HLCALL = $3FFA
defc IXCALL = $3FFD
defc OPEN = $3EB1
defc UNLINK = $3EB4
defc CHMOD = $3EC6
defc READ = $3EC9
defc WRITE = $3ECC
defc LSEEK = $3ECF
defc VCLOSE = $3ED2
defc SETMOUNTPOINT = $3EE7
defc O_RDONLY = $0001
defc O_WRONLY_TRUNC = $0202
defc O_WRONLY_CREATE_TRUNC = $0302
defc CREATE_MODE = $01B6
defc XFS_COMMIT = $8000
defc SEEK_SET = 0
defc SPXI_FLAG_VERSION_MARKER = 1
defc SPXI_FLAG_LOCAL_LAUNCHER = 2
defc COPY_BUFFER = $6B00
defc COPY_CHUNK = 1024

; The Resource Index mounts the published resource on slot 2 and leaves it
; selected (docs/porting.md). Source lookups select that slot explicitly
; instead of inheriting whatever the launcher, BASIC or the player left in the
; global current mount point; destination lookups always select slot 0.
IFNDEF INSTALL_SOURCE_SLOT
    defc INSTALL_SOURCE_SLOT = 2
ENDIF

IFNDEF PROGRESS_X
    defc PROGRESS_X = 8
ENDIF
IFNDEF PROGRESS_Y
    defc PROGRESS_Y = 21
ENDIF
IFNDEF PROGRESS_WIDTH
    defc PROGRESS_WIDTH = 16
ENDIF
IFNDEF SCREEN_ATTR
    defc SCREEN_ATTR = $5800
ENDIF
IFNDEF PROGRESS_ATTR
    defc PROGRESS_ATTR = $46
ENDIF

SECTION code_user
ORG $6000
PUBLIC installer_start

installer_start:
    push ix
    push iy
    call ui_init
    ld a,'P'
    ld (error_stage),a
    ld hl,status_package
    call ui_status
    call fetch_package
    jp c,installer_failed
    call progress_step
    ld hl,status_checking
    call ui_status
    call local_version_current
    jr nz,installer_update
    ld hl,status_current
    call ui_status
    call progress_complete
    jp installer_ready
installer_update:
    ld a,'K'
    ld (error_stage),a
    ld hl,status_cache
    call ui_status
    call cache_package
    jp c,installer_failed
    call progress_step
    ld a,'I'
    ld (error_stage),a
    ld hl,status_install
    call ui_status
    call install_entries
    jp c,installer_failed
    ld a,'X'
    ld (error_stage),a
    ld hl,status_cleanup
    call ui_status
    call remove_temp_checked
    jp c,installer_failed
installer_ready:
    ld hl,status_ready
    call ui_status
    call progress_complete
    ld bc,0
    ld hl,0
    pop iy
    pop ix
    ret
installer_failed:
    ld (error_code),a
    call cleanup_handles
    call cleanup_new_target
    call cleanup_temp
    call ui_error
    call error_hold
    ld bc,1
    ld hl,1
    pop iy
    pop ix
    ret

; Read/close the complete remote package. No XFS call precedes validation.
fetch_package:
    xor a
    ld (source_open),a
    ld a,INSTALL_SOURCE_SLOT
    call select_slot
    ret c
    ld hl,INSTALL_PACKAGE_PATH
    ld de,O_RDONLY
    ld bc,0
    ld ix,OPEN
    call IXCALL
    ret c
    ld (source_fd),a
    ld a,1
    ld (source_open),a
    ld hl,INSTALL_PACKAGE_SIZE
    ld (remaining),hl
    ld hl,COPY_BUFFER
    ld (io_ptr),hl
    call read_exact
    ret c
    call close_source_checked
    ret c
    ld hl,COPY_BUFFER
    ld bc,INSTALL_PACKAGE_SIZE
    call crc16_ccitt
    ld hl,INSTALL_PACKAGE_CRC
    or a
    sbc hl,de
    ld a,$FE
    scf
    ret nz
    jp validate_package

; The BASIC report that follows a failed USR overwrites the status row, so
; hold the rendered "ERROR X XX" long enough to be read. Bounded: no key, no
; interrupt and no ROM call can leave the installer stuck here.
error_hold:
    ld d,8
error_hold_outer:
    ld bc,0
error_hold_inner:
    dec bc
    ld a,b
    or c
    jr nz,error_hold_inner
    dec d
    jr nz,error_hold_outer
    ret
