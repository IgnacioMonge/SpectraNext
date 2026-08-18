SECTION code_user

PUBLIC _spxn_data_border

; void spxn_data_border(uint8_t colour) __z88dk_fastcall
_spxn_data_border:
    ld   a, l
    out  ($FE), a
    ret
