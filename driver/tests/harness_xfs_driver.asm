; Host-harness driver for adapters/xfs_compat.asm.
;
; Replays the portable configuration-save transaction from docs/porting.md
; ("Creating persistent state") through the compatibility seam, against the
; emulated ROM in driver/installer/harness_rom.asm. The stage codes match the
; ones a consumer reports, so a failure here names the same step the product
; would name on hardware.

SECTION code_user
ORG $6000

PUBLIC xfs_test_start
PUBLIC xfs_stage
PUBLIC xfs_failed
PUBLIC xfs_existed
PUBLIC xfs_record
PUBLIC xfs_test_mode

IFDEF SPXN_XFS_KEEP_HANDLES
EXTERN _spxn_xfs_open_keep
EXTERN _spxn_xfs_use_keep
EXTERN _spxn_xfs_release_keep
EXTERN _spxn_xfs_close_active
IFDEF SPXN_ROM_HELD
EXTERN _spxn_rom_held
ENDIF
ENDIF
EXTERN _esx_freplace
EXTERN _esx_fopen
EXTERN _esx_fopen_update
EXTERN _esx_fseek_end
EXTERN _esx_fcreate
EXTERN _esx_fread
EXTERN _esx_fwrite
EXTERN _esx_fclose
EXTERN _spxn_xfs_fseek
EXTERN _esx_funlink
EXTERN _esx_frename
EXTERN _esx_opendir
EXTERN _esx_readdir
EXTERN _esx_mkdir
EXTERN _esx_commit
EXTERN _esx_handle
EXTERN _esx_buf
EXTERN _esx_count
EXTERN _esx_result
EXTERN _spxn_rom_error
EXTERN _spxn_xfs_dir_scratch
EXTERN _spxn_xfs_scratch_preserve_base

defc STAGE_OK          = 0
defc STAGE_DATA        = 1
defc STAGE_DIR_CLOSE   = 2
defc STAGE_DIR_CREATE  = 3
defc STAGE_DIR_VERIFY  = 4
defc STAGE_OLD_CLOSE   = 5
defc STAGE_FILE_CREATE = 6
defc STAGE_FILE_WRITE  = 7
defc STAGE_FILE_CLOSE  = 8
defc STAGE_FILE_COMMIT = 9
defc RECORD_SIZE       = 32
defc PRESERVE_SIZE     = 64

xfs_test_start:
    ld a,(xfs_test_mode)
    cp 28
    jp nc,xfs_boundary_start
    cp 19
    jp nc,xfs_relative_start
IFDEF SPXN_XFS_KEEP_HANDLES
    cp 9
    jp nc,xfs_keep_start
ENDIF
    cp 1
    jp z,xfs_missing_parent_start
    cp 2
    jp z,xfs_long_name_start
    cp 3
    jp z,xfs_overlong_path_start
    cp 5
    jp z,xfs_readdir_guard_start
    cp 6
    jp z,xfs_failed_predecessor_close_start
    cp 8
    jp z,xfs_failed_predecessor_mode_start
    cp 7
    jp z,xfs_seek_start
    cp 4
    call z,xfs_guard_fill
    ld a,STAGE_DATA
    ld (xfs_stage),a
    xor a
    ld (xfs_existed),a

    ld hl,cfg_dir
    call _esx_opendir
    ld a,(_esx_handle)
    or a
    jr z,make_dir
close_dir:
    ld a,STAGE_DIR_CLOSE
    ld (xfs_stage),a
    call _esx_fclose
    ld a,l
    or a
    jp nz,fail
    jr have_dir
make_dir:
    ld a,STAGE_DIR_CREATE
    ld (xfs_stage),a
    ld hl,cfg_dir
    call _esx_mkdir
    call result_zero
    jp z,fail
    ld a,STAGE_DIR_VERIFY
    ld (xfs_stage),a
    ld hl,cfg_dir
    call _esx_opendir
    ld a,(_esx_handle)
    or a
    jp z,fail
    jr close_dir
have_dir:
    ld a,STAGE_FILE_CREATE
    ld (xfs_stage),a
    ld hl,cfg_path
    call _esx_freplace
    ld a,(_esx_handle)
    or a
    jp z,fail
    ld a,(_esx_result)
    ld (xfs_existed),a

file_open:

    ld hl,xfs_record
    ld (_esx_buf),hl
    ld hl,RECORD_SIZE
    ld (_esx_count),hl
    ld a,STAGE_FILE_WRITE
    ld (xfs_stage),a
    call _esx_fwrite
    ld hl,(_esx_result)
    ld de,RECORD_SIZE
    or a
    sbc hl,de
    jr z,written
    ; A short or failed write removes only the file this call created.
    call _esx_fclose
    ld a,STAGE_FILE_WRITE
    ld (xfs_stage),a
    call unlink_if_new
    jp fail

written:
    ld a,STAGE_FILE_CLOSE
    ld (xfs_stage),a
    call _esx_fclose
    ld a,l
    or a
    jr z,file_closed
    call unlink_if_new
    jp fail
file_closed:
    ld a,(xfs_existed)
    or a
    jr nz,done
    ld a,STAGE_FILE_COMMIT
    ld (xfs_stage),a
    ld hl,cfg_path
    call _esx_commit
    call result_zero
    jr nz,done
    call unlink_if_new
    jp fail

done:
    ld a,(xfs_test_mode)
    cp 4
    jr nz,done_pass
    call xfs_guard_check
    jp nz,fail
done_pass:
    xor a
    ld (xfs_stage),a
    ld (xfs_failed),a
    ret

xfs_missing_parent_start:
    ld a,STAGE_FILE_CREATE
    ld (xfs_stage),a
    ld hl,missing_parent_path
    call _esx_freplace
    ld a,(_esx_handle)
    or a
    jp nz,fail
    call _spxn_rom_error
    ld a,l
    cp $02
    jp nz,fail
    jp done

xfs_long_name_start:
    ld a,STAGE_FILE_CREATE
    ld (xfs_stage),a
    ld hl,long_path
    call _esx_freplace
    ld a,(_esx_handle)
    or a
    jp z,fail
    ld a,(_esx_result)
    cp 1
    jp nz,fail
    call _esx_fclose
    ld a,l
    or a
    jp z,done
    jp fail

xfs_overlong_path_start:
    ld hl,_spxn_xfs_dir_scratch
    ld (hl),$A5
    ld de,255
    add hl,de
    ld (hl),$5A
    ld hl,overlong_path
    call _esx_freplace
    ld a,(_esx_handle)
    or a
    jp nz,fail
    call _spxn_rom_error
    ld a,l
    cp $15
    jp nz,fail
    ld hl,_spxn_xfs_dir_scratch
    ld a,(hl)
    cp $A5
    jp nz,fail
    ld de,255
    add hl,de
    ld a,(hl)
    cp $5A
    jp nz,fail
    jp done

xfs_readdir_guard_start:
    call xfs_guard_fill
    ld hl,cfg_dir
    call _esx_opendir
    ld a,(_esx_handle)
    or a
    jp z,fail
    ld hl,xfs_record
    ld (_esx_buf),hl
    call _esx_readdir
    call xfs_guard_check
    jp nz,fail
    call _esx_fclose
    ld a,l
    or a
    jp z,done
    jp fail

xfs_failed_predecessor_close_start:
    ; A failed implicit close must block the next OPEN and retain the original
    ; directory descriptor so an explicit retry still uses CLOSEDIR.
    ld hl,cfg_dir
    call _esx_opendir
    ld a,(_esx_handle)
    or a
    jp z,fail
    ld hl,cfg_path
    call _esx_fopen
    ld a,(_esx_handle)
    or a
    jp nz,fail
    call _esx_fclose
    ld a,l
    or a
    jp z,done
    jp fail

xfs_failed_predecessor_mode_start:
    ; A failed VCLOSE consumes its descriptor; neither I/O nor retry is safe.
    ld a,STAGE_FILE_CREATE
    ld (xfs_stage),a
    ld hl,cfg_path
    call _esx_fcreate
    ld a,(_esx_handle)
    or a
    jp z,fail
    ld hl,cfg_path
    call _esx_fopen
    ld a,(_esx_handle)
    or a
    jp nz,fail

    ld hl,xfs_record
    ld (_esx_buf),hl
    ld hl,1
    ld (_esx_count),hl
    call _esx_fread
    ld hl,(_esx_result)
    ld a,h
    or l
    jp nz,fail

    call _esx_fwrite
    call result_zero
    jp nz,fail

    call _esx_fclose
    ld a,l
    cp $FF
    jp nz,fail
    jp done

xfs_seek_start:
    ld hl,cfg_path
    call _esx_fopen
    ld a,(_esx_handle)
    or a
    jp z,fail
    ld hl,2
    call _spxn_xfs_fseek
    ld a,l
    cp 1
    jp nz,fail
    call _esx_fclose
    ld a,l
    or a
    jp z,done
    jp fail

xfs_relative_start:
    ; Exercise GETCWD failure with no binding and each predecessor kind.
IFDEF SPXN_XFS_KEEP_HANDLES
    cp 26
    jr z,xfs_relative_borrowed_predecessor
    cp 27
    jr z,xfs_relative_borrowed_predecessor
ENDIF
    cp 20
    jr z,xfs_relative_write_predecessor
    cp 23
    jr z,xfs_relative_write_predecessor
    cp 21
    jr z,xfs_relative_read_predecessor
    cp 22
    jr nz,xfs_relative_replace
    ld hl,cfg_dir
    call _esx_opendir
    jr xfs_relative_predecessor_ready
xfs_relative_write_predecessor:
    ld hl,cfg_path
    call _esx_fopen_update
    jr xfs_relative_predecessor_ready
xfs_relative_read_predecessor:
    ld hl,cfg_path
    call _esx_fopen
    jr xfs_relative_predecessor_ready
IFDEF SPXN_XFS_KEEP_HANDLES
xfs_relative_borrowed_predecessor:
    ld hl,remote_ovl
    call _spxn_xfs_open_keep
    ld a,l
    ld (keep_ovl),a
ENDIF
xfs_relative_predecessor_ready:
    ld a,(_esx_handle)
    or a
    jp z,fail
xfs_relative_replace:
    ld hl,relative_path
    call _esx_freplace
    ld a,(xfs_test_mode)
    cp 25
    jp z,xfs_relative_success
    ld a,(_esx_handle)
    or a
    jp nz,fail
    call result_zero
    jp nz,fail
    call _spxn_rom_error
    ld a,l
    cp $12
    jp nz,fail
    ; A hidden predecessor may only be closed: neither I/O direction is live.
    ld hl,xfs_record
    ld (_esx_buf),hl
    ld hl,1
    ld (_esx_count),hl
    call _esx_fread
    call result_zero
    jp nz,fail
    call _esx_fwrite
    call result_zero
    jp nz,fail
    call _esx_readdir
    call result_zero
    jp nz,fail
    ld hl,0
    call _spxn_xfs_fseek
    ld a,l
    or a
    jp nz,fail
    call _esx_fseek_end
    ld a,l
    cp $FF
    jp nz,fail
    ld a,(xfs_test_mode)
IFDEF SPXN_XFS_KEEP_HANDLES
    cp 26
    jr z,xfs_relative_release_keep
    cp 27
    jr nz,xfs_relative_owned_cleanup
    call _esx_fclose
    ld a,l
    or a
    jp nz,fail
xfs_relative_release_keep:
    ld a,(keep_ovl)
    ld l,a
    call _spxn_xfs_release_keep
    ld a,l
    or a
    jp nz,fail
    call _spxn_xfs_close_active
    ld a,l
    or a
    jp nz,fail
    jp done
xfs_relative_owned_cleanup:
ENDIF
    cp 19
    jp z,done
    cp 24
    jp z,done
    call _esx_fclose
    ld a,(xfs_test_mode)
    cp 23
    jr nz,xfs_relative_close_checked
    ld a,l
    cp $FF
    jp nz,fail
    jp done
xfs_relative_close_checked:
    ld a,l
    or a
    jp nz,fail
    jp done
xfs_relative_success:
    ld a,(_esx_handle)
    or a
    jp z,fail
    call result_zero
    jp nz,fail
    call _esx_fclose
    ld a,l
    or a
    jp nz,fail
    jp done

IFDEF SPXN_XFS_KEEP_HANDLES
xfs_keep_start:
IFDEF SPXN_ROM_HELD
    ld a,1
    ld (_spxn_rom_held),a
    ld a,(xfs_test_mode)
ENDIF
    cp 18
    jp z,xfs_keep_cleanup_start
    cp 10
    jp z,xfs_keep_invalid_start
    cp 13
    jp z,xfs_keep_predecessor_start
    cp 15
    jp z,xfs_keep_predecessor_start
    cp 14
    jp z,xfs_keep_ff_start
    cp 16
    jp z,xfs_keep_ff_start
    ld hl,remote_ovl
    call _spxn_xfs_open_keep
    ld a,l
    or a
    jp z,fail
    ld (keep_ovl),a
    ld a,(xfs_test_mode)
    cp 11
    jp z,xfs_keep_release_failure
    cp 12
    jp z,xfs_keep_seek_failure
    cp 17
    jp z,xfs_keep_invalid_bind
    ld hl,remote_dat
    call _spxn_xfs_open_keep
    ld a,l
    or a
    jp z,fail
    ld (keep_dat),a
    ; Regular local lookups detach the borrowed fd without closing it.
    ld hl,cfg_path
    call _esx_freplace
    ld a,(_esx_handle)
    or a
    jp z,fail
    ld hl,xfs_record
    ld (_esx_buf),hl
    ld hl,RECORD_SIZE
    ld (_esx_count),hl
    call _esx_fwrite
    ld hl,(_esx_result)
    ld de,RECORD_SIZE
    or a
    sbc hl,de
    jp nz,fail
    call _esx_fclose
    ld a,l
    or a
    jp nz,fail
    ld hl,cfg_path
    call _esx_commit
    call result_zero
    jp z,fail
    ld a,(keep_ovl)
    ld l,a
    call _spxn_xfs_use_keep
    ld a,l
    cp 1
    jp nz,fail
    ld hl,0
    call _spxn_xfs_fseek
    ld a,l
    cp 1
    jp nz,fail
    call xfs_keep_read
    jp nz,fail
    ld a,(xfs_record)
    cp 'O'
    jp nz,fail
    call _esx_fwrite
    call result_zero
    jp nz,fail
    call _esx_fclose
    ld a,l
    or a
    jp nz,fail
    ld a,(keep_dat)
    ld l,a
    call _spxn_xfs_use_keep
    ld a,l
    cp 1
    jp nz,fail
    ld hl,0
    call _spxn_xfs_fseek
    ld a,l
    cp 1
    jp nz,fail
    call xfs_keep_read
    jp nz,fail
    ld a,(xfs_record)
    cp 'D'
    jp nz,fail
    ; Releasing a different retained fd must leave the active borrow intact.
    ld a,(keep_ovl)
    ld l,a
    call _spxn_xfs_release_keep
    ld a,l
    or a
    jp nz,fail
    call xfs_keep_read
    jp nz,fail
    ld a,(xfs_record)
    cp 'T'
    jp nz,fail
    ld a,(keep_dat)
    ld l,a
    call _spxn_xfs_release_keep
    ld a,l
    or a
    jp nz,fail
    call _esx_fread
    call result_zero
    jp nz,fail
    jp done

xfs_keep_cleanup_start:
    call _spxn_xfs_close_active
    ld a,l
    or a
    jp nz,fail
    ld hl,remote_ovl
    call _spxn_xfs_open_keep
    ld a,l
    or a
    jp z,fail
    ld (keep_ovl),a
    call _spxn_xfs_close_active
    ld a,l
    or a
    jp nz,fail
    call _spxn_xfs_close_active
    ld a,l
    or a
    jp nz,fail
    ld hl,cfg_path
    call _esx_fopen
    ld a,(_esx_handle)
    or a
    jp z,fail
    call _spxn_xfs_close_active
    ld a,l
    or a
    jp nz,fail
    call _spxn_xfs_close_active
    ld a,l
    or a
    jp nz,fail
    ld a,(keep_ovl)
    ld l,a
    call _spxn_xfs_release_keep
    ld a,l
    or a
    jp nz,fail
    jp done

xfs_keep_invalid_bind:
    ld hl,0
    call _spxn_xfs_use_keep
    ld a,l
    or a
    jp nz,fail
    call _esx_fread
    call result_zero
    jp nz,fail
    ld a,(keep_ovl)
    ld l,a
    call _spxn_xfs_release_keep
    ld a,l
    or a
    jp nz,fail
    jp done

xfs_keep_invalid_start:
    ld hl,remote_missing
    call _spxn_xfs_open_keep
    ld a,l
    or a
    jp nz,fail
    call _esx_fread
    call result_zero
    jp nz,fail
    ld hl,0
    call _spxn_xfs_use_keep
    ld a,l
    or a
    jp nz,fail
    call _esx_fread
    call result_zero
    jp nz,fail
    ld hl,0
    call _spxn_xfs_release_keep
    ld a,l
    cp $FF
    jp nz,fail
    jp done

xfs_keep_release_failure:
    ld a,(keep_ovl)
    ld l,a
    call _spxn_xfs_release_keep
    ld a,l
    cp $FF
    jp nz,fail
    call _spxn_rom_error
    ld a,l
    cp $12
    jp nz,fail
    call xfs_keep_read
    call result_zero
    jp nz,fail
    ; Reassignment of the consumed byte must create a fresh live borrow.
    ld hl,remote_dat
    call _spxn_xfs_open_keep
    ld a,l
    ld (keep_ovl),a
    call xfs_keep_read
    jp nz,fail
    ld a,(xfs_record)
    cp 'D'
    jp nz,fail
    ld a,(keep_ovl)
    ld l,a
    call _spxn_xfs_release_keep
    ld a,l
    or a
    jp nz,fail
    call _esx_fread
    call result_zero
    jp nz,fail
    jp done

xfs_keep_seek_failure:
    ld hl,0
    call _spxn_xfs_fseek
    ld a,l
    or a
    jp nz,fail
    call xfs_keep_read
    jp nz,fail
    ld a,(xfs_record)
    cp 'O'
    jp nz,fail
    ld a,(keep_ovl)
    ld l,a
    call _spxn_xfs_release_keep
    ld a,l
    or a
    jp nz,fail
    jp done

xfs_keep_predecessor_start:
    ; Failed local VCLOSE blocks this attempt but consumes its private fd.
    ld hl,cfg_path
    call _esx_fcreate
    ld a,(_esx_handle)
    or a
    jp z,fail
    ld a,(xfs_test_mode)
    cp 15
    jr z,xfs_keep_predecessor_open
    ld hl,1
    call _spxn_xfs_use_keep
    ld a,l
    or a
    jp nz,fail
    jr xfs_keep_predecessor_checked
xfs_keep_predecessor_open:
    ld hl,remote_ovl
    call _spxn_xfs_open_keep
    ld a,l
    or a
    jp nz,fail
xfs_keep_predecessor_checked:
    call _esx_fread
    call result_zero
    jp nz,fail
    call _spxn_xfs_close_active
    ld a,l
    or a
    jp nz,fail
    jp done

xfs_keep_ff_start:
    ld hl,remote_ovl
    call _spxn_xfs_open_keep
    ld a,l
    or a
    jp nz,fail
    call _esx_fread
    call result_zero
    jp nz,fail
    ld a,(xfs_test_mode)
    cp 16
    jp nz,done
    call _spxn_xfs_close_active
    ld a,l
    or a
    jp nz,fail
    jp done

xfs_keep_read:
    ld hl,xfs_record
    ld (_esx_buf),hl
    ld hl,2
    ld (_esx_count),hl
    call _esx_fread
    ld hl,(_esx_result)
    ld de,2
    or a
    sbc hl,de
    ret
remote_ovl: defm "APP.OVL",0
remote_dat: defm "APP.DAT",0
remote_missing: defm "MISSING.OVL",0
keep_ovl: defb 0
keep_dat: defb 0
ENDIF

xfs_boundary_start:
IFDEF SPXN_ROM_HELD
    push af
    ld a,1
    ld (_spxn_rom_held),a
    pop af
ENDIF
    cp 30
    jp z,xfs_boundary_owned_alias
    cp 28
    jr nz,xfs_boundary_invoke_ready
    ld hl,cfg_path
    call _esx_fopen_update
    ld a,(_esx_handle)
    or a
    jp z,fail
xfs_boundary_invoke_ready:
IFDEF SPXN_XFS_TEST_TNFS_PATH
    ld a,(xfs_tnfs_alias)
    or a
    jr z,xfs_boundary_rom_ready
    ld hl,($3EB2)
    ld (xfs_tnfs_original_open),hl
    ld hl,xfs_tnfs_mock_open
    ld ($3EB2),hl
xfs_boundary_rom_ready:
ENDIF
    ld hl,xfs_boundary_dest
    ld (_esx_buf),hl
    ld hl,(xfs_boundary_path_ptr)
    call xfs_boundary_invoke
    ld a,(_esx_handle)
    ld (xfs_boundary_handle),a
    ld hl,(_esx_result)
    ld (xfs_boundary_result),hl
    call _spxn_rom_error
    ld (xfs_boundary_error),hl
    ld a,(xfs_test_mode)
IFDEF SPXN_XFS_KEEP_HANDLES
    cp 32
    jr z,xfs_boundary_keep_read
ENDIF
    cp 31
    jr z,xfs_boundary_write_record
    cp 28
    jr nz,xfs_boundary_close
xfs_boundary_write_record:
    ld hl,xfs_record
    ld (_esx_buf),hl
    ld hl,1
    ld a,(xfs_test_mode)
    cp 31
    jr nz,xfs_boundary_count_ready
    ld hl,RECORD_SIZE
xfs_boundary_count_ready:
    ld (_esx_count),hl
    call _esx_fwrite
    ld hl,(_esx_result)
    ld (xfs_boundary_write),hl
xfs_boundary_close:
    call _esx_fclose
    ld (xfs_boundary_close_result),hl
    jp done
IFDEF SPXN_XFS_KEEP_HANDLES
xfs_boundary_keep_read:
    ld hl,xfs_record
    ld (_esx_buf),hl
    ld hl,4
    ld (_esx_count),hl
    call _esx_fread
    ld hl,(_esx_result)
    ld (xfs_boundary_read),hl
    ld a,(xfs_boundary_handle)
    ld l,a
    call _spxn_xfs_release_keep
    ld (xfs_boundary_close_result),hl
    jp done
ENDIF
xfs_boundary_invoke:
    ld ix,(xfs_boundary_entry)
    jp (ix)
xfs_boundary_owned_alias:
IFDEF SPXN_XFS_KEEP_HANDLES
    ld hl,cfg_path
    call _esx_fopen_update
    ld a,(_esx_handle)
    ld l,a
    call _spxn_xfs_use_keep
    ld a,l
    or a
    jp nz,fail
    ld hl,xfs_record
    ld (_esx_buf),hl
    ld hl,1
    ld (_esx_count),hl
    call _esx_fwrite
    call result_zero
    jp z,fail
    call _esx_fclose
    ld a,l
    or a
    jp nz,fail
    jp done
ELSE
    jp fail
ENDIF
xfs_boundary_entry: defw _esx_fopen
xfs_boundary_path_ptr: defw xfs_boundary_path
xfs_boundary_path: defs 258,0
xfs_boundary_dest: defs 258,0
xfs_boundary_handle: defb 0
xfs_boundary_error: defw 0
xfs_boundary_result: defw 0
xfs_boundary_write: defw 0
xfs_boundary_close_result: defw 0
xfs_boundary_read: defw 0

IFDEF SPXN_XFS_TEST_TNFS_PATH
; Bounded module classifier stand-in; production provider paging has its own
; executable gate. Clobber caller registers to bind the OPEN preservation ABI.
PUBLIC xfs_test_tnfs_path
xfs_test_tnfs_path:
    ld (xfs_tnfs_source),hl
    ld a,(xfs_tnfs_probes)
    inc a
    ld (xfs_tnfs_probes),a
    ld a,(hl)
    sub '0'
    cp 4
    jr nc,xfs_tnfs_current
    ld b,a
    inc hl
    ld a,(hl)
    cp ':'
    ld a,b
    jr z,xfs_tnfs_provider_slot
xfs_tnfs_current:
    ld a,($3F6F)
xfs_tnfs_provider_slot:
    ld b,a
    ld a,(xfs_tnfs_slot)
    cp b
    ld hl,0
    jr nz,xfs_tnfs_classified
    inc l
xfs_tnfs_classified:
    ld bc,$BEEF
    ld de,$D00D
    ret

; The shared mock stores only short names. This test-only vector records the
; complete real OPEN input, then opens a short alias with real descriptor I/O.
xfs_tnfs_mock_open:
    ld (xfs_tnfs_open_source),hl
    ld (xfs_tnfs_open_flags),de
    ld (xfs_tnfs_open_mode),bc
    ld hl,xfs_tnfs_alias_path
    ld ix,(xfs_tnfs_original_open)
    jp (ix)
xfs_tnfs_original_open: defw 0
xfs_tnfs_alias_path: defm "/TNFS-LONG",0
xfs_tnfs_alias: defb 0
xfs_tnfs_slot: defb 2
xfs_tnfs_source: defw 0
xfs_tnfs_open_source: defw 0
xfs_tnfs_open_flags: defw 0
xfs_tnfs_open_mode: defw 0
xfs_tnfs_probes: defb 0
ENDIF

xfs_guard_fill:
    ld hl,_spxn_xfs_scratch_preserve_base
    ld b,PRESERVE_SIZE
    ld a,$A5
xfs_guard_fill_loop:
    ld (hl),a
    inc hl
    djnz xfs_guard_fill_loop
    ret

; Z when the declared live range survived the scratch-using call.
xfs_guard_check:
    ld hl,_spxn_xfs_scratch_preserve_base
    ld b,PRESERVE_SIZE
xfs_guard_check_loop:
    ld a,(hl)
    cp $A5
    ret nz
    inc hl
    djnz xfs_guard_check_loop
    xor a
    ret
fail:
    ld a,1
    ld (xfs_failed),a
    ret

unlink_if_new:
    ld a,(xfs_existed)
    or a
    ret nz
    ld hl,cfg_path
    jp _esx_funlink

; Z when esx_result is zero.
result_zero:
    ld hl,(_esx_result)
    ld a,h
    or l
    ret

cfg_dir:    defm "/CFG",0
cfg_path:   defm "/CFG/APP.CFG",0
missing_parent_path: defm "/MISSING/CHILD.CFG",0
long_path: defm "/CFG/ABCDEFGHIJKLMNO",0
relative_path: defm "APP.CFG",0
overlong_path: defm "/"
               defs 255,'A'
               defb 0
xfs_test_mode: defb 0
xfs_stage:  defb $FF
xfs_failed: defb $FF
xfs_existed: defb 0
xfs_record: defm "MSCF"
            defs RECORD_SIZE - 4, $A5

; The comms driver's detect path is the only user of these; the storage seam
; never reaches them from this harness.
PUBLIC asm_z80_push_di
PUBLIC asm_z80_pop_ei
asm_z80_push_di:
asm_z80_pop_ei:
    ret
