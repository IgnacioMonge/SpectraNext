IFNDEF INSTALL_PACKAGE_SIZE
    defc INSTALL_PACKAGE_SIZE = 0
ENDIF
IFNDEF INSTALL_PACKAGE_CRC
    defc INSTALL_PACKAGE_CRC = 0
ENDIF
defc ROM_HLCALL = $3FFA
defc ROM_IXCALL = $3FFD
defc PAGEIN = $3FF9
defc PAGEOUT = $007C
defc PUSHPAGEA = $3E81
defc POPPAGEA = $3E84
defc RESERVEPAGE = $3E9F
defc FREEPAGE = $3EA2
defc OPEN = $3EB1
defc UNLINK = $3EB4
defc CHMOD = $3EC6
defc READ = $3EC9
defc WRITE = $3ECC
defc LSEEK = $3ECF
defc VCLOSE = $3ED2
defc RENAME = $3EE4
defc SETMOUNTPOINT = $3EE7
defc O_RDONLY = $0001
defc O_WRONLY_TRUNC = $0202
defc O_WRONLY_CREATE_TRUNC = $0302
defc CREATE_MODE = $01B6
defc XFS_COMMIT = $8000
defc XFS_ENOENT = $02
defc XFS_EIO = $03
defc SEEK_SET = 0
defc SEEK_END = 2
defc SPXI_FLAG_VERSION_MARKER = 1
defc SPXI_FLAG_LOCAL_LAUNCHER = 2
defc COMPACT_COPY_BUFFER = $6C00
defc COMPACT_PACKAGE_SIZE = $9400
defc SPLIT_COPY_BUFFER = $6DA0
defc SPLIT_PRIMARY_SIZE = $9260
IF INSTALL_PACKAGE_SIZE <= COMPACT_PACKAGE_SIZE
    defc COPY_BUFFER = COMPACT_COPY_BUFFER
    defc COPY_PRIMARY_SIZE = COMPACT_PACKAGE_SIZE
ELSE
    defc COPY_BUFFER = SPLIT_COPY_BUFFER
    defc COPY_PRIMARY_SIZE = SPLIT_PRIMARY_SIZE
ENDIF
defc COPY_SPILL_SIZE = $29A0
defc COPY_STAGING_SIZE = COPY_PRIMARY_SIZE + COPY_SPILL_SIZE
defc COPY_CHUNK = 1024
; ZX printer buffer: 256 bytes outside the loading screen and package staging.
defc VERIFY_BUFFER = $5B00
defc SRAM_WINDOW = $1000
defc SRAM_WINDOW_END = $2000
defc SRAM_PAGE_SIZE = SRAM_WINDOW_END - SRAM_WINDOW
defc SRAM_PREFIX_SIZE = COPY_CHUNK
; RESERVEPAGE consumes A: the ROM writes it into its allocation table as the
; owner of the slot it hands back, and a zero byte in that table means "free".
; The tag must therefore be non-zero, or the page is returned without ever
; being reserved and the next call yields the same page again.
defc SRAM_OWNER_TAG = 'S'

IF COPY_BUFFER + COPY_PRIMARY_SIZE != $10000
    ERROR "primary package staging must end exactly at $10000"
ENDIF
IF INSTALL_PACKAGE_SIZE > COPY_STAGING_SIZE
    ERROR "SPXI package exceeds SRAM staging capacity"
ENDIF
IF SRAM_PREFIX_SIZE + COPY_SPILL_SIZE > 3 * SRAM_PAGE_SIZE
    ERROR "SPXI SRAM staging exceeds three reserved cartridge pages"
ENDIF
IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
    defc SRAM_STAGED_SIZE = SRAM_PREFIX_SIZE + INSTALL_PACKAGE_SIZE - COPY_PRIMARY_SIZE
    defc SRAM_PAGES = (SRAM_STAGED_SIZE + SRAM_PAGE_SIZE - 1) / SRAM_PAGE_SIZE
ENDIF

; Inherit the mount used by the bootstrap to load the installer and screen. Load
; Resource URL need not use the Index's slot 2. An explicit source override
; remains available to fixed-slot hosts; destination lookups select slot 0.

; Production installers use the final SPXV entry as a transaction marker and
; verify every immutable target before accepting it. Development builds may
; deliberately exercise the full transaction again without changing version.
IFNDEF INSTALL_FORCE_INSTALL
    defc INSTALL_FORCE_INSTALL = 0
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
    call ui_init
    ld a,'P'
    ld (error_stage),a
    ld hl,install_identity
    call ui_status
IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
    call sram_reserve
    jp c,installer_failed
ENDIF
    call fetch_package
    jp c,installer_failed
    call progress_prepared
IF INSTALL_FORCE_INSTALL
    jr installer_update
ELSE
    call local_version_current
    jp c,installer_failed
    or a
    jr z,installer_version_equal
    cp 2
    jr z,installer_current      ; a newer install is never checked against old CRCs
    jr installer_update
installer_version_equal:
    call local_files_current
    jr nz,installer_update
installer_current:
IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
    call sram_release
ENDIF
    ld hl,status_current
    call ui_status
    call progress_complete
    call ready_hold
    jr installer_success
ENDIF
installer_update:
    ld a,'K'
    ld (error_stage),a
    call cache_package
    jp c,installer_failed
IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
    call sram_release
ENDIF
    call progress_cached
installer_install:
    ld a,'I'
    ld (error_stage),a
    ld hl,status_install
    call ui_status
    call install_entries
    jp c,installer_failed
    ld a,'X'
    ld (error_stage),a
    call remove_temp_checked
    jp c,installer_failed
installer_ready:
    call progress_complete
    ld hl,status_ready
    call ui_status
    call ready_hold
installer_success:
    ld bc,0
    ld hl,0
    pop iy
    pop ix
    ret
installer_failed:
    ld (error_code),a
    call cleanup_handles
    call cleanup_replace
    call cleanup_temp
IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
    call sram_release
ENDIF
    call ui_error
    call error_hold
    ld bc,1
    ld hl,1
    pop iy
    pop ix
    ret

; Every ROM trampoline maps cartridge flash over the IM1 vector. Preserve the
; caller's IFF across each call, including error paths, without changing the
; ROM's returned AF/BC/DE/HL. The installer is foreground-only and non-reentrant.
HLCALL:
    push af
    ld a,i
    jp pe,installer_hlcall_iff_saved
    ld a,i
installer_hlcall_iff_saved:
    di
    jp pe,installer_hlcall_iff_enabled
    xor a
    jr installer_hlcall_iff_stored
installer_hlcall_iff_enabled:
    ld a,1
installer_hlcall_iff_stored:
    ld (rom_iff_state),a
    pop af
    call ROM_HLCALL
    jr installer_rom_return

IXCALL:
    push af
    ld a,i
    jp pe,installer_ixcall_iff_saved
    ld a,i
installer_ixcall_iff_saved:
    di
    jp pe,installer_ixcall_iff_enabled
    xor a
    jr installer_ixcall_iff_stored
installer_ixcall_iff_enabled:
    ld a,1
installer_ixcall_iff_stored:
    ld (rom_iff_state),a
    pop af
    call ROM_IXCALL
installer_rom_return:
    ld (rom_result_hl),hl
    push af
    pop hl
    ld (rom_result_af),hl
    ld a,(rom_iff_state)
    or a
    jr nz,installer_rom_return_enabled
    ld hl,(rom_result_af)
    push hl
    pop af
    ld hl,(rom_result_hl)
    ret
installer_rom_return_enabled:
    ld hl,(rom_result_af)
    push hl
    pop af
    ld hl,(rom_result_hl)
    ei
    ret

; Read/close the complete remote package. No XFS call precedes validation.
fetch_package:
    xor a
    ld (source_open),a
IFDEF INSTALL_SOURCE_SLOT
    ld a,INSTALL_SOURCE_SLOT
    call select_slot
    ret c
ENDIF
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
    ; ROM file I/O requires Spectrum RAM. Preserve the first transfer chunk
    ; in cartridge SRAM, reuse COPY_BUFFER as the bounce buffer for the tail,
    ; then put the prefix back. VRAM is never package staging.
    ld hl,COPY_BUFFER
    ld bc,COPY_PRIMARY_SIZE
    call crc16_ccitt
    ld (expected_crc),de
    call sram_reset
    ld bc,SRAM_PREFIX_SIZE
    call sram_store
    ld hl,SRAM_WINDOW+SRAM_PREFIX_SIZE
    ld (sram_ptr),hl
    ld hl,INSTALL_PACKAGE_SIZE-COPY_PRIMARY_SIZE
    ld (remaining),hl
    call read_sram_tail
    ret c
ENDIF
IF INSTALL_PACKAGE_SIZE <= COPY_PRIMARY_SIZE
    call read_exact
ENDIF
    ret c
    call close_source_checked
    ret c
IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
    call sram_reset
    ld bc,SRAM_PREFIX_SIZE
    call sram_load
    call sram_advance
    ld de,(expected_crc)
ELSE
    ld hl,COPY_BUFFER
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

; Keep the completed bar and READY receipt visible before BASIC resumes.
; One 16-bit busy pass is bounded and lasts about 0.5 s at 3.5 MHz.
ready_hold:
    ld bc,0
ready_hold_loop:
    dec bc
    ld a,b
    or c
    jr nz,ready_hold_loop
    ret
