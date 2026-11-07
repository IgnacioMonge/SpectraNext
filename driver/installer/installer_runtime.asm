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
defc DISABLETRAP = $3E7B        ; spectranet.inc; the $3F7B in memory.md was wrong
defc O_RDONLY = $0001
defc O_WRONLY_TRUNC = $0202
defc O_WRONLY_CREATE_TRUNC = $0302
defc CREATE_MODE = $01B6
defc XFS_COMMIT = $8000
defc XFS_ENOENT = $02
defc XFS_EIO = $03
defc SEEK_SET = 0
defc SEEK_END = 2
defc SPXI_FORMAT = 2
defc SPXI_HEADER_SIZE = 12
defc SPXI_ENTRY_SIZE = 32
defc SPXI_BLOCK_HEADER_SIZE = 6
defc SPXI_FLAG_VERSION_MARKER = 1
defc SPXI_FLAG_LOCAL_LAUNCHER = 2

; RAM map above the installer image. tools/installer_package.py binds the same
; values and tools/build_installer.py rejects an image that reaches WORK_BASE.
;   WORK_BASE     SPXI header and table copy (at most 12 + 15 * 32 bytes)
;   CRC_TABLE     CRC-16 lookup, high bytes then low bytes, page aligned
;   OUT_BASE      network bounce buffer, then the block output window, with the
;                 packed block ending at $FFFF for in-place ZX0 expansion
defc WORK_BASE = $7000
defc TABLE_BUFFER = WORK_BASE
defc TABLE_CAPACITY = $0200
defc CRC_TABLE = TABLE_BUFFER + TABLE_CAPACITY
defc OUT_BASE = CRC_TABLE + $0200
defc BLOCK_CAPACITY = $10000 - OUT_BASE
defc IO_CHUNK = 1024

; The package is staged only in cartridge SRAM pages obtained from the ROM
; allocator, so the whole RAM window stays free for expansion and the product
; files never need a staged copy on XFS. The allocator owns 25 slots; $C1/$C2
; are the ROM's NMI screen copy.
defc SRAM_WINDOW = $1000
defc SRAM_PAGE_SIZE = $1000
defc SRAM_MAX_PAGES = 23
defc SRAM_PAGES = (INSTALL_PACKAGE_SIZE + SRAM_PAGE_SIZE - 1) / SRAM_PAGE_SIZE
; RESERVEPAGE consumes A: the ROM writes it into its allocation table as the
; owner of the slot it hands back, and a zero byte in that table means "free".
; The tag must therefore be non-zero, or the page is returned without ever
; being reserved and the next call yields the same page again.
defc SRAM_OWNER_TAG = 'S'

IF SPXI_HEADER_SIZE + 15 * SPXI_ENTRY_SIZE > TABLE_CAPACITY
    ERROR "SPXI table exceeds its RAM buffer"
ENDIF
IF CRC_TABLE & $FF
    ERROR "CRC table must be page aligned"
ENDIF
IF INSTALL_PACKAGE_SIZE < SPXI_HEADER_SIZE
    ERROR "SPXI package is smaller than its header"
ENDIF
IF SRAM_PAGES > SRAM_MAX_PAGES
    ERROR "SPXI package exceeds cartridge SRAM staging capacity"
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

; Controller fetch: firmware 1.4 only, off until a hardware proof. The
; controller copies the package (cp) and loads it page by page (operation 8);
; no Z80 network READ is made.
IFNDEF INSTALL_CONTROLLER_FETCH
    defc INSTALL_CONTROLLER_FETCH = 0
ENDIF
defc SPECTRANEXT = $3EF0        ; IXCALL, controller operation in A
defc CONTROLLER_ENGINE = 6
defc CONTROLLER_LOAD = 8
; Operation 8 request: path[128], offset s32, page, page offset u16 (left 0),
; length u32. Built in the output window, which stage P does not use.
defc LOAD_REQUEST = OUT_BASE
defc LOAD_OFFSET = LOAD_REQUEST + $80
defc LOAD_PAGE = LOAD_REQUEST + $84
defc LOAD_LENGTH = LOAD_REQUEST + $87
defc LOAD_REQUEST_SIZE = $8B
IF INSTALL_CONTROLLER_FETCH
    defc FETCH_CHUNK = SRAM_PAGE_SIZE
ELSE
    defc FETCH_CHUNK = IO_CHUNK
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

; Stage P fetches and validates; no XFS call precedes its end. Stage V checks
; the installed version and files, stage I is the local transaction. Every
; failure renders "ERROR <stage> <code>": ROM errno bytes are below $24, $FE is
; a failed integrity or structure check and $FD means too few free SRAM pages.
installer_start:
    push ix
    push iy
    ld hl,run_state
    ld de,run_state+1
    ld bc,run_state_end-run_state-1
    ld (hl),0
    ldir                        ; a re-run without reloading starts clean
    call ui_init
    call crc_table_init
    ; A tape load earlier in the session leaves the ROM's programmable trap
    ; armed; an M1 fetch at its address inside cart flash during any ROM call
    ; would then open the NMI menu (memory.md). The product's own %tapein
    ; launch arms it again for itself.
    ld hl,DISABLETRAP
    call HLCALL
    ld a,'P'
    ld (error_stage),a
    ld hl,install_identity
    call ui_status
    call fetch_package
    jp c,installer_failed
    call validate_package
    jp c,installer_failed
    ld a,PROGRESS_FETCHED_TARGET
    call progress_set_target
    ld a,'V'
    ld (error_stage),a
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
    call sram_release
    ld hl,status_current
    call ui_status
    call progress_complete
    call ready_hold
    jr installer_success
ENDIF
installer_update:
    ld a,'I'
    ld (error_stage),a
    ld hl,status_install
    call ui_status
    call install_entries
    jp c,installer_failed
    call sram_release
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
    call sram_release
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
    push iy
    push ix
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
    push iy
    push ix
    call ROM_IXCALL
installer_rom_return:
    ; The ROM promises neither IX nor IY (spxn_rom.asm). IM1 KEYBOARD writes
    ; through IY once interrupts return, so restore both before any EI.
    pop ix
    pop iy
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

IF INSTALL_CONTROLLER_FETCH
; Reserve the pages, let the controller copy the package from the current
; mount (a prefix-less cp input) into its private RAM XFS, load the copy one
; page per operation 8, then remove it whether or not that worked. Controller
; failures read as EIO: their own bytes would collide with $FE, $FD and $01.
fetch_package:
IFDEF INSTALL_SOURCE_SLOT
    ld a,INSTALL_SOURCE_SLOT
    call select_slot
    ret c
ENDIF
    call sram_reserve
    ret c
    ld hl,INSTALL_PACKAGE_PATH
    ld de,controller_package
    ld bc,engine_cp
    call controller_engine
    call nc,controller_load
    push af
    ld hl,controller_package
    ld de,controller_package    ; rm reads no output
    ld bc,engine_rm
    call controller_engine
    pop hl
    ret c                       ; the copy could not be removed
    push hl
    pop af
    ret c
    jr staged_crc

; HL = input, DE = output, BC = engine name.
controller_engine:
    ld a,CONTROLLER_ENGINE
; A = controller operation.
controller_call:
    ld ix,SPECTRANEXT
    call IXCALL
    ret nc
    ld a,XFS_EIO
    ret

; One operation 8 per reserved page: package offset sram_pos into page
; sram_pages[fetch_pages], since fetch_progress counts the pages loaded.
controller_load:
    ld hl,LOAD_REQUEST
    ld de,LOAD_REQUEST+1
    ld bc,LOAD_REQUEST_SIZE-1
    ld (hl),0
    ldir
    ld hl,controller_package
    ld de,LOAD_REQUEST
    ld bc,engine_cp-controller_package
    ldir
    ld hl,0
    call sram_seek
controller_load_loop:
    call fetch_request          ; one page or the rest; Z when done
    ret z
    ld (LOAD_LENGTH),hl
    ld (requested),hl
    ld hl,(sram_pos)
    ld (LOAD_OFFSET),hl
    ld a,(sram_pos+2)
    ld (LOAD_OFFSET+2),a
    ld a,(fetch_pages)
    ld e,a
    ld d,0
    ld hl,sram_pages
    add hl,de
    ld a,(hl)
    ld (LOAD_PAGE),a
    ld hl,LOAD_REQUEST
    ld a,CONTROLLER_LOAD
    call controller_call
    ret c
    ld a,d
    or e
    jp nz,io_error
    ld bc,(requested)
    sbc hl,bc
    jp nz,io_error              ; short: the copy is truncated
    call sram_skip
    call fetch_progress
    jr controller_load_loop

controller_package: defm "/SPXI.PKG", 0
engine_cp:          defm "cp", 0
engine_rm:          defm "rm", 0
ELSE
; Open the remote package, reserve its SRAM pages, read it whole into them
; through the bounce buffer, then close it. The network is never used again,
; and no XFS call happens before the CRC and every structural check have
; passed. Pages are reserved after the OPEN, so a ROM module that allocates a
; page when it opens a network file still finds one.
fetch_package:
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
    call sram_reserve
    ret c
    ld hl,0
    call sram_seek
fetch_loop:
    call fetch_request
    jr z,fetch_done
    ld b,h
    ld c,l
    ld (requested),bc
    ld a,(source_fd)
    ld de,OUT_BASE
    ld hl,READ
    call HLCALL
    ret c
    ld a,b
    or c
    jp z,io_error
    ld hl,(requested)
    or a
    sbc hl,bc
    jp c,io_error
    ld hl,OUT_BASE
    call sram_write
    ret c
    call fetch_progress
    jr fetch_loop
fetch_done:
    call close_source_checked
    ret c
ENDIF
; Take the CRC from what SRAM hands back, not from the bounce buffer, so a
; page that did not keep its bytes fails here, before any XFS call. Each page
; is mapped once and checked in place. sram_crc cannot fail: the package ends
; exactly at INSTALL_PACKAGE_SIZE.
staged_crc:
    ld hl,0
    call sram_seek
    ld hl,$FFFF
    ld (package_crc),hl
IF INSTALL_PACKAGE_SIZE > $F000
    ld bc,$F000
    call sram_crc
    ld bc,INSTALL_PACKAGE_SIZE - $F000
ELSE
    ld bc,INSTALL_PACKAGE_SIZE
ENDIF
    call sram_crc
    ld hl,INSTALL_PACKAGE_CRC
    ld de,(package_crc)
    or a
    sbc hl,de
    ret z
    ld a,$FE
    scf
    ret

; HL = min(INSTALL_PACKAGE_SIZE - sram_pos, FETCH_CHUNK). Z when nothing remains.
fetch_request:
    ld hl,INSTALL_PACKAGE_SIZE & $FFFF
    ld de,(sram_pos)
    or a
    sbc hl,de
    ld a,(sram_pos+2)
    ld e,a
    ld a,INSTALL_PACKAGE_SIZE >> 16
    sbc a,e
    jr nz,fetch_request_full
    ld a,h
    or l
    ret z
    ld a,h
    cp FETCH_CHUNK/256
    ret c
fetch_request_full:
    ld hl,FETCH_CHUNK
    ld a,h
    or a
    ret

; Advance the bar by PROGRESS_FETCHED_TARGET / SRAM_PAGES for every staged
; page completed. The remainder is carried, so the bar lands on the target.
fetch_progress:
    ld hl,(sram_pos+1)
    srl h
    rr l
    srl h
    rr l
    srl h
    rr l
    srl h
    rr l                        ; L = whole pages staged
fetch_progress_loop:
    ld a,(fetch_pages)
    cp l
    ret nc
    inc a
    ld (fetch_pages),a
    ld a,(fetch_acc)
    add a,PROGRESS_FETCHED_TARGET
fetch_progress_divide:
    cp SRAM_PAGES
    jr c,fetch_progress_store
    sub SRAM_PAGES
    ld h,a
    ld a,(bar_target)
    inc a
    ld (bar_target),a
    ld a,h
    jr fetch_progress_divide
fetch_progress_store:
    ld (fetch_acc),a
    push hl
    call progress_fill
    pop hl
    jr fetch_progress_loop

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
