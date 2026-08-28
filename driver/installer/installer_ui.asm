; Fixed, centred 64x16 overlay. The source SCR remains untouched on disk;
; runtime owns only these eight cells on the selected top/bottom two rows.

defc BAR_ATTR_ADDR = SCREEN_ATTR + PROGRESS_Y * 32 + PROGRESS_X
defc STATUS_ROW = PROGRESS_Y + 1
defc STATUS_ATTR_ADDR = SCREEN_ATTR + STATUS_ROW * 32
defc BAR_PIXEL_Y = PROGRESS_Y * 8
defc BAR_CLEAR_BITMAP = $4000 + ((BAR_PIXEL_Y & $07) * 256) + ((BAR_PIXEL_Y & $38) * 4) + ((BAR_PIXEL_Y & $C0) * 32) + PROGRESS_X
defc BAR_TOP_Y = BAR_PIXEL_Y + 2
defc BAR_BITMAP = $4000 + ((BAR_TOP_Y & $07) * 256) + ((BAR_TOP_Y & $38) * 4) + ((BAR_TOP_Y & $C0) * 32) + PROGRESS_X
defc BAR_BOTTOM_Y = BAR_TOP_Y + 3
defc BAR_BOTTOM_BITMAP = $4000 + ((BAR_BOTTOM_Y & $07) * 256) + ((BAR_BOTTOM_Y & $38) * 4) + ((BAR_BOTTOM_Y & $C0) * 32) + PROGRESS_X
defc BAR_FILL_Y = BAR_TOP_Y + 1
defc BAR_FILL_BASE = $4000 + ((BAR_FILL_Y & $07) * 256) + ((BAR_FILL_Y & $38) * 4) + ((BAR_FILL_Y & $C0) * 32)
defc STATUS_PIXEL_Y = STATUS_ROW * 8
defc STATUS_BITMAP = $4000 + ((STATUS_PIXEL_Y & $07) * 256) + ((STATUS_PIXEL_Y & $38) * 4) + ((STATUS_PIXEL_Y & $C0) * 32)
defc STATUS_TEXT_Y = STATUS_PIXEL_Y + 1
defc STATUS_TEXT_BITMAP = $4000 + ((STATUS_TEXT_Y & $07) * 256) + ((STATUS_TEXT_Y & $38) * 4) + ((STATUS_TEXT_Y & $C0) * 32)
IFNDEF UI_ATTR
    defc UI_ATTR = $47
ENDIF
IFNDEF BAR_UI_ATTR
    defc BAR_UI_ATTR = UI_ATTR
ENDIF
IFNDEF STATUS_UI_ATTR
    defc STATUS_UI_ATTR = UI_ATTR
ENDIF
defc BAR_INTERIOR = PROGRESS_WIDTH * 8 - 10
defc BAR_START_X = PROGRESS_X * 8 + 5
defc PANEL_NIBBLE_X = PROGRESS_X * 2
defc PANEL_NIBBLE_WIDTH = PROGRESS_WIDTH * 2

; Progress units are download, cache, each package entry, and cleanup. The
; package validator has populated entry_count before the first call here.
progress_step:
    ld a,(progress_step_no)
    ld e,a
    ld a,(entry_count)
    add a,3
    ld c,a
    ld a,e
    cp c
    ret nc
    inc a
    ld (progress_step_no),a
    ld e,a
    cp c
    jr z,progress_step_final

    ; Rounded proportional target: BAR_INTERIOR * completed / total. The
    ; bounded local arithmetic avoids a division-library pull (total <= 18).
    ld b,a
    ld de,BAR_INTERIOR
    ld hl,0
progress_target_product:
    add hl,de
    djnz progress_target_product
    ld a,c
    srl a
    ld e,a
    ld d,0
    add hl,de
    ld e,c
    ld d,0
    ld b,0
progress_target_divide:
    or a
    sbc hl,de
    jr c,progress_target_ready
    inc b
    jr progress_target_divide
progress_target_ready:
    ld a,b
    ld (bar_target),a
    jr progress_fill
progress_step_final:
    ld a,BAR_INTERIOR
    ld (bar_target),a
progress_fill:
    ld a,(bar_pixels)
    ld b,a
    ld a,(bar_target)
    cp b
    jr z,progress_filled
    ld a,b
    call progress_fill_pixel
    ld a,(bar_pixels)
    inc a
    ld (bar_pixels),a
    jr progress_fill
progress_filled:
    ret

progress_fill_pixel:
    add a,BAR_START_X
    ld c,a
    and 7
    ld b,a
    ld a,$80
    jr z,progress_mask_ready
progress_mask_shift:
    rrca
    djnz progress_mask_shift
progress_mask_ready:
    ld e,a
    ld a,c
    srl a
    srl a
    srl a
    ld c,a
    ld b,0
    ld hl,BAR_FILL_BASE
    add hl,bc
    ld b,2
progress_fill_rows:
    ld a,e
    or (hl)
    ld (hl),a
    call pixel_down_hl
    djnz progress_fill_rows
    ret

progress_complete:
    ; Verification may establish that no install work is needed. Complete in
    ; one bounded draw instead of replaying a synthetic schedule.
    ld a,BAR_INTERIOR
    ld (bar_target),a
    jr progress_fill

ui_init:
    xor a
    out ($FE),a
    ld (progress_step_no),a
    ld (bar_pixels),a
    call ui_clear_bar
    call ui_clear_status
    ld hl,BAR_ATTR_ADDR
    ld b,PROGRESS_WIDTH
    ld a,BAR_UI_ATTR
ui_bar_attrs:
    ld (hl),a
    inc hl
    djnz ui_bar_attrs
    ld hl,BAR_BITMAP
    call ui_bar_horizontal
    ld hl,BAR_BOTTOM_BITMAP
    call ui_bar_horizontal
    ld hl,BAR_FILL_BASE + PROGRESS_X
    ld b,2
ui_bar_sides:
    ld a,(hl)
    or $08
    ld (hl),a
    push hl
    ld de,PROGRESS_WIDTH - 1
    add hl,de
    ld a,(hl)
    or $10
    ld (hl),a
    pop hl
    call pixel_down_hl
    djnz ui_bar_sides
    ret

ui_clear_bar:
    ld hl,BAR_CLEAR_BITMAP
    ld b,8
ui_clear_bar_scanline:
    push bc
    push hl
    ld c,PROGRESS_WIDTH
    xor a
ui_clear_bar_pixels:
    ld (hl),a
    inc hl
    dec c
    jr nz,ui_clear_bar_pixels
    pop hl
    call pixel_down_hl
    pop bc
    djnz ui_clear_bar_scanline
    ret

ui_bar_horizontal:
    ld (hl),$0F
    inc hl
    ld b,PROGRESS_WIDTH - 2
ui_bar_horizontal_middle:
    ld (hl),$FF
    inc hl
    djnz ui_bar_horizontal_middle
    ld (hl),$F0
    ret

ui_clear_status:
    ld hl,STATUS_BITMAP + PROGRESS_X
    ld b,8
ui_clear_status_scanline:
    push bc
    ld c,PROGRESS_WIDTH
    xor a
ui_clear_status_pixels:
    ld (hl),a
    inc l
    dec c
    jr nz,ui_clear_status_pixels
    ld a,l
    sub PROGRESS_WIDTH
    ld l,a
    inc h
    pop bc
    djnz ui_clear_status_scanline
    ld hl,STATUS_ATTR_ADDR + PROGRESS_X
    ld b,PROGRESS_WIDTH
    ld a,STATUS_UI_ATTR
ui_clear_status_attrs:
    ld (hl),a
    inc hl
    djnz ui_clear_status_attrs
    ret

ui_status:
    push hl
    ld b,0
ui_status_count:
    ld a,(hl)
    or a
    jr z,ui_status_centred
    inc hl
    inc b
    jr ui_status_count
ui_status_centred:
    ld a,PANEL_NIBBLE_WIDTH
    sub b
    srl a
    jr nc,ui_status_origin
    or $80                     ; odd slack: shift the 4 px glyph grid by 2 px
ui_status_origin:
    add a,PANEL_NIBBLE_X
    ld (ui_nibble),a
    call ui_clear_status
    pop hl
ui_status_next:
    ld a,(hl)
    or a
    ret z
    inc hl
    push hl
    call ui_draw_char
    pop hl
    jr ui_status_next

ui_draw_char:
    push ix
    cp '0'
    jr c,ui_draw_char_advance
    cp '9'+1
    jr c,ui_draw_char_digit
    cp 'A'
    jr c,ui_draw_char_advance
    cp 'Z'+1
    jr nc,ui_draw_char_advance
    sub 'A'-10
    jr ui_draw_char_glyph
ui_draw_char_digit:
    sub '0'
ui_draw_char_glyph:
    ld l,a
    ld h,0
    ld e,a
    ld d,0
    add hl,hl
    add hl,de
    ld de,ui_font
    add hl,de
    push hl
    pop ix
    ld hl,STATUS_TEXT_BITMAP
    ld a,(ui_nibble)
    and $7F
    srl a
    add a,l
    ld l,a
    ld a,(ix+0)
    rrca
    rrca
    rrca
    rrca
    call ui_expand_font_row
    inc h
    ld a,(ix+0)
    call ui_expand_font_row
    inc h
    ld a,(ix+1)
    rrca
    rrca
    rrca
    rrca
    call ui_expand_font_row
    inc h
    ld a,(ix+1)
    call ui_expand_font_row
    inc h
    ld a,(ix+2)
    rrca
    rrca
    rrca
    rrca
    call ui_expand_font_row
    inc h
    ld a,(ix+2)
    call ui_expand_font_row
ui_draw_char_advance:
    ld a,(ui_nibble)
    inc a
    ld (ui_nibble),a
    pop ix
    ret

ui_expand_font_row:
    and $0F
    ld e,a
    ld d,0
    push hl
    ld hl,ui_font_lut
    add hl,de
    ld a,(hl)
    ld e,a
    pop hl
    ld a,(ui_nibble)
    bit 7,a
    jr nz,ui_expand_font_shifted
    and 1
    ld a,e
    jr nz,ui_expand_font_right
    and $F0
    jr ui_expand_font_merge
ui_expand_font_right:
    and $0F
ui_expand_font_merge:
    or (hl)
    ld (hl),a
    ret

ui_expand_font_shifted:
    and 1
    ld a,e
    rrca
    rrca
    jr nz,ui_expand_font_shifted_right
    and $3C
    or (hl)
    ld (hl),a
    ret
ui_expand_font_shifted_right:
    ld e,a
    and $03
    or (hl)
    ld (hl),a
    inc l
    ld a,e
    and $C0
    or (hl)
    ld (hl),a
    dec l
    ret

pixel_down_hl:
    inc h
    ld a,h
    and 7
    ret nz
    ld a,l
    add a,32
    ld l,a
    ret c
    ld a,h
    sub 8
    ld h,a
    ret

ui_error:
    ld a,(error_code)
    out ($FE),a
    ld a,(error_stage)
    ld (status_error+6),a
    ld a,(error_code)
    push af
    rrca
    rrca
    rrca
    rrca
    call ui_error_nibble
    ld (status_error+8),a
    pop af
    call ui_error_nibble
    ld (status_error+9),a
    ld hl,status_error
    jp ui_status

ui_error_nibble:
    and $0F
    add a,$90
    daa
    adc a,$40
    daa
    ret

status_package:  defm "DOWNLOADING",0
status_checking: defm "CHECKING VERSION",0
status_current:  defm "UP TO DATE",0
status_cache:    defm "PREPARING",0
status_install:  defm "INSTALLING",0
status_cleanup:  defm "FINISHING",0
status_ready:    defm "READY",0
status_error:    defm "ERROR X XX",0

ui_font_lut:
    defb $00,$22,$44,$55,$66,$88,$AA,$CC,$EE,$FF
ui_font:
    ; Three packed rows per glyph, ordered 0-9 then A-Z. Spaces and other
    ; unsupported status characters use the normal advance-only path above.
    defb $26,$68,$62,$27,$22,$28,$26,$12,$58,$81,$21,$62,$56,$68,$11,$85,$71,$17
    defb $45,$76,$62,$81,$12,$22,$26,$26,$62,$26,$64,$17,$26,$68,$66,$76,$76,$67
    defb $45,$55,$54,$76,$66,$67,$85,$75,$58,$85,$75,$55,$26,$58,$62,$66,$86,$66
    defb $82,$22,$28,$41,$11,$62,$66,$87,$66,$55,$55,$58,$68,$88,$66,$86,$66,$66
    defb $26,$66,$62,$76,$67,$55,$26,$66,$74,$76,$67,$66,$45,$21,$62,$82,$22,$22
    defb $66,$66,$68,$66,$66,$62,$66,$88,$82,$66,$26,$66,$66,$62,$22,$81,$22,$58
