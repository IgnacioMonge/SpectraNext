IFNDEF INSTALL_PACKAGE_SIZE
    defc INSTALL_PACKAGE_SIZE = 0
ENDIF
IFNDEF INSTALL_PACKAGE_CRC
    defc INSTALL_PACKAGE_CRC = 0
ENDIF
IFNDEF INSTALL_SCREEN_PACKED_SIZE
    defc INSTALL_SCREEN_PACKED_SIZE = 0
ENDIF
IFNDEF INSTALL_SCREEN_RESIDENT_SIZE
    defc INSTALL_SCREEN_RESIDENT_SIZE = 0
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
defc COMPACT_COPY_BUFFER = $6B20
defc COMPACT_PACKAGE_SIZE = $94E0
defc SPLIT_COPY_BUFFER = $6C00
defc SPLIT_PRIMARY_SIZE = $9400
IF INSTALL_PACKAGE_SIZE <= COMPACT_PACKAGE_SIZE
    defc COPY_BUFFER = COMPACT_COPY_BUFFER
    defc COPY_PRIMARY_SIZE = COMPACT_PACKAGE_SIZE
ELSE
    defc COPY_BUFFER = SPLIT_COPY_BUFFER
    defc COPY_PRIMARY_SIZE = SPLIT_PRIMARY_SIZE
ENDIF
defc COPY_SPILL_BUFFER = $4000
defc COPY_SPILL_SIZE = $1800
defc COPY_STAGING_SIZE = COPY_PRIMARY_SIZE + COPY_SPILL_SIZE
defc SCREEN_STAGING_END = $5B00
defc COPY_CHUNK = 1024

IF COPY_BUFFER + COPY_PRIMARY_SIZE != $10000
    ERROR "primary package staging must end exactly at $10000"
ENDIF
IF COPY_SPILL_BUFFER + COPY_SPILL_SIZE > SCREEN_STAGING_END
    ERROR "package spill exceeds screen staging RAM"
ENDIF

IF INSTALL_PACKAGE_SIZE > COPY_STAGING_SIZE
    ERROR "SPXI package exceeds split staging RAM"
ENDIF
IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
    ; The package spill grows up from $4000. Keep the prefix of the complete
    ; RCS+ZX0 screen backup below COPY_BUFFER and relocate only the tail that
    ; the package would overwrite into the unused screen suffix.
    defc SCREEN_BACKUP_BUFFER = COPY_SPILL_BUFFER + INSTALL_PACKAGE_SIZE - COPY_PRIMARY_SIZE
    defc SCREEN_BACKUP_SIZE = SCREEN_STAGING_END - SCREEN_BACKUP_BUFFER
    defc SCREEN_BACKUP_RELOCATED_SIZE = INSTALL_SCREEN_PACKED_SIZE-INSTALL_SCREEN_RESIDENT_SIZE
    IF INSTALL_SCREEN_PACKED_SIZE = 0
        ERROR "split staging requires a loading-screen backup"
    ENDIF
    IF INSTALL_SCREEN_RESIDENT_SIZE > INSTALL_SCREEN_PACKED_SIZE
        ERROR "invalid resident loading-screen backup size"
    ENDIF
    IF SCREEN_BACKUP_RELOCATED_SIZE > SCREEN_BACKUP_SIZE
        ERROR "package plus loading-screen backup exceeds screen staging RAM"
    ENDIF
ENDIF

; The Resource Index mounts the published resource on slot 2 and leaves it
; selected (docs/porting.md). Source lookups select that slot explicitly
; instead of inheriting whatever the launcher, BASIC or the player left in the
; global current mount point; destination lookups always select slot 0.
IFNDEF INSTALL_SOURCE_SLOT
    defc INSTALL_SOURCE_SLOT = 2
ENDIF

IFNDEF PROGRESS_X
    defc PROGRESS_X = 12
ENDIF
IFNDEF PROGRESS_Y
    defc PROGRESS_Y = 22
ENDIF
IFNDEF PROGRESS_WIDTH
    defc PROGRESS_WIDTH = 8
ENDIF
IFNDEF SCREEN_ATTR
    defc SCREEN_ATTR = $5800
ENDIF
SECTION code_user
ORG $6000
PUBLIC installer_start

installer_start:
    push ix
    push iy
IF INSTALL_PACKAGE_SIZE <= COPY_PRIMARY_SIZE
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
ELSE
    ; The package tail temporarily owns the bitmap. Keep the two strict phases
    ; (complete remote read, then XFS) free of screen writes and restore the
    ; supplied loading screen before entering the normal visible install UI.
    call save_staging_screen
    ld a,'P'
    ld (error_stage),a
    call fetch_package
    jp c,installer_failed
    call local_version_current
    jr nz,installer_large_update
    call restore_staging_screen
    call ui_init
    ld hl,status_current
    call ui_status
    call progress_complete
    jp installer_ready
installer_large_update:
    ld a,'K'
    ld (error_stage),a
    call cache_package
    jp c,installer_failed
    call restore_staging_screen
    call ui_init
    call progress_step
    call progress_step
ENDIF
installer_install:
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
IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
    call restore_staging_screen
    call ui_init
ENDIF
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
IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
    ld hl,COPY_PRIMARY_SIZE
    ld (remaining),hl
    call read_exact
    ret c
    ld hl,INSTALL_PACKAGE_SIZE-COPY_PRIMARY_SIZE
    ld (remaining),hl
    ld hl,COPY_SPILL_BUFFER
    ld (io_ptr),hl
ENDIF
    call read_exact
    ret c
    call close_source_checked
    ret c
    ld hl,COPY_BUFFER
IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
    ld bc,COPY_PRIMARY_SIZE
    call crc16_ccitt
    ld hl,COPY_SPILL_BUFFER
    ld bc,INSTALL_PACKAGE_SIZE-COPY_PRIMARY_SIZE
    call crc16_ccitt_continue
ELSE
    ld bc,INSTALL_PACKAGE_SIZE
    call crc16_ccitt
ENDIF
    ld hl,INSTALL_PACKAGE_CRC
    or a
    sbc hl,de
    ld a,$FE
    scf
    ret nz
    jp validate_package

IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
save_staging_screen:
    xor a
    ld (screen_restored),a
    ld hl,INSTALL_SCREEN_PACKED+INSTALL_SCREEN_RESIDENT_SIZE
    ld de,SCREEN_BACKUP_BUFFER
    ld bc,SCREEN_BACKUP_RELOCATED_SIZE
    jr copy_screen_backup

restore_staging_screen:
    ld a,(screen_restored)
    or a
    ret nz
    ; Rejoin the resident prefix and relocated tail above dead package RAM,
    ; then restore the complete bitmap and attributes in physical SCR order.
    ld hl,INSTALL_SCREEN_PACKED
    ld de,$10000-INSTALL_SCREEN_PACKED_SIZE
    ld bc,INSTALL_SCREEN_RESIDENT_SIZE
    call copy_screen_backup
    ld hl,SCREEN_BACKUP_BUFFER
    ld de,$10000-INSTALL_SCREEN_PACKED_SIZE+INSTALL_SCREEN_RESIDENT_SIZE
    ld bc,SCREEN_BACKUP_RELOCATED_SIZE
    call copy_screen_backup
    ld hl,$10000-INSTALL_SCREEN_PACKED_SIZE
    ld de,$4000
    call dzx0_smartrcs
    ld a,1
    ld (screen_restored),a
    ret

copy_screen_backup:
    ld a,b
    or c
    ret z
    ldir
    ret
ENDIF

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
