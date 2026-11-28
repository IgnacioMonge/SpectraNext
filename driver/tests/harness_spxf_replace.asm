; Executable ABI/transaction driver for spxf_replace_atomic.
;
; Loaded at $6000 by installer/harness_rom.asm.  The host patches the four
; argument words, runs the real ROM trampoline and inspects these result slots.

SECTION code_user
ORG $6000

PUBLIC atomic_test_start
PUBLIC atomic_target_arg
PUBLIC atomic_temp_arg
PUBLIC atomic_buf_arg
PUBLIC atomic_len_arg
PUBLIC atomic_result
PUBLIC atomic_sp_before
PUBLIC atomic_sp_after
PUBLIC atomic_ix_before
PUBLIC atomic_ix_after
PUBLIC atomic_iy_before
PUBLIC atomic_iy_after
PUBLIC atomic_target
PUBLIC atomic_target_same
PUBLIC atomic_temp
PUBLIC atomic_buf
PUBLIC atomic_empty
PUBLIC atomic_space
PUBLIC atomic_trailing_space
PUBLIC atomic_prefixed
PUBLIC atomic_long_target
PUBLIC atomic_long_temp
PUBLIC atomic_overlong

PUBLIC _atomic_target_arg
PUBLIC _atomic_temp_arg
PUBLIC _atomic_buf_arg
PUBLIC _atomic_len_arg

EXTERN _atomic_test_invoke

atomic_test_start:
    ld (atomic_sp_before),sp
    push ix
    pop hl
    ld (atomic_ix_before),hl
    push iy
    pop hl
    ld (atomic_iy_before),hl

    call _atomic_test_invoke

    ld (atomic_result),hl
    ld (atomic_sp_after),sp
    push ix
    pop hl
    ld (atomic_ix_after),hl
    push iy
    pop hl
    ld (atomic_iy_after),hl
    ret

atomic_target_arg: defw atomic_target
atomic_temp_arg:   defw atomic_temp
atomic_buf_arg:    defw atomic_buf
atomic_len_arg:    defw 4

defc _atomic_target_arg = atomic_target_arg
defc _atomic_temp_arg   = atomic_temp_arg
defc _atomic_buf_arg    = atomic_buf_arg
defc _atomic_len_arg    = atomic_len_arg

atomic_result:     defw 0
atomic_sp_before:  defw 0
atomic_sp_after:   defw 0
atomic_ix_before:  defw 0
atomic_ix_after:   defw 0
atomic_iy_before:  defw 0
atomic_iy_after:   defw 0

atomic_target:      defm "/TARGET.CFG",0
atomic_target_same: defm "/TARGET.CFG",0
atomic_temp:        defm "/TARGET.TMP",0
atomic_buf:         defm "NEW!"
atomic_empty:       defb 0
atomic_space:       defm " ",0
atomic_trailing_space: defm "/TARGET.CFG ",0
atomic_prefixed:    defm "0:/TARGET.CFG",0
PUBLIC atomic_prefix_temp
PUBLIC atomic_foreign_temp
PUBLIC atomic_nested_temp
atomic_prefix_temp: defm "0:/TARGET.TMP",0
atomic_foreign_temp: defm "3:/TARGET.TMP",0
atomic_nested_temp: defm "0:3:/TARGET.TMP",0
PUBLIC atomic_max_target
PUBLIC atomic_max_temp
PUBLIC atomic_max_prefix_temp
PUBLIC atomic_128
PUBLIC atomic_prefix_128
PUBLIC atomic_prefix_empty
PUBLIC atomic_prefix_space
atomic_max_target: defm "/"
                   defs 126,'A'
                   defb 0
atomic_max_temp: defm "/"
                 defs 126,'B'
                 defb 0
atomic_max_prefix_temp: defm "0:/"
                        defs 126,'B'
                        defb 0
atomic_128: defm "/"
            defs 127,'C'
            defb 0
atomic_prefix_128: defm "0:/"
                   defs 127,'C'
                   defb 0
atomic_prefix_empty: defm "0:",0
atomic_prefix_space: defm "0: ",0
atomic_long_target: defm "/"
                    defs 254,'A'
                    defb 0
atomic_long_temp:   defm "/"
                    defs 254,'B'
                    defb 0
atomic_overlong:    defm "/"
                    defs 255,'C'
                    defb 0
