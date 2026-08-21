; Progress UI. Only the selected character-cell attributes are changed.
progress_step:
    ld a,(progress_step_no)
    cp PROGRESS_WIDTH
    ret nc
    ld e,a
    ld d,0
    ld hl,SCREEN_ATTR+PROGRESS_Y*32+PROGRESS_X
    add hl,de
    ld (hl),PROGRESS_ATTR
    inc a
    ld (progress_step_no),a
    ret
progress_complete:
    ld a,(progress_step_no)
    cp PROGRESS_WIDTH
    ret nc
    call progress_step
    jr progress_complete
ui_init:
    xor a
    ld (progress_step_no),a
    ret
ui_error:
    ld a,(error_code)
    out ($FE),a
    ret
