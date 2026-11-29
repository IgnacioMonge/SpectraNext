SECTION code_user
PUBLIC _spxinput_kempston
_spxinput_kempston:
    ld bc,$001F
    in l,(c)
    ld h,0
    ret
