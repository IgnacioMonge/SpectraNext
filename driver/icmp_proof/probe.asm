; Classic Spectrum ROM frame clock, modulo 65536. BASIC uses IM 1.
SECTION code_user
PUBLIC _icmp_ticks
PUBLIC _icmp_wait

_icmp_ticks:
    ld hl,(23672)
    ret

_icmp_wait:
    ei
    halt
    ret
