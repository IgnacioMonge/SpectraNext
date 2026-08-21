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
defc CURRENT_MOUNTPOINT = $3F6F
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
defc ENTRY_SCRATCH = $6A00
defc VERSION_SCRATCH = $6AE0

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
    defc PROGRESS_ATTR = $70
ENDIF

SECTION code_user
ORG $6000
PUBLIC installer_start

installer_start:
    push ix
    push iy
    ld a,(CURRENT_MOUNTPOINT)
    cp 4
    jr c,source_slot_ok
    ld a,$FE
    jp installer_failed
source_slot_ok:
    ld (source_slot),a
    call ui_init
    call fetch_package
    jp c,installer_failed
    call progress_step
    call local_version_current
    jr nz,installer_update
    call progress_complete
    jp installer_ready
installer_update:
    call cache_package
    jp c,installer_failed
    call progress_step
    call install_entries
    jp c,installer_failed
    call remove_temp_checked
    jp c,installer_failed
installer_ready:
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
    ld bc,1
    ld hl,1
    pop iy
    pop ix
    ret

; Read/close the complete remote package. No XFS call precedes validation.
fetch_package:
    xor a
    ld (source_open),a
    ld a,(source_slot)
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
