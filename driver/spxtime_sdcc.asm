; Standalone overlays do not pull newlib's tiny BC-relative 16-bit struct
; helper automatically. The DE-relative primitive is already resident in
; sdcc_iy programs; provide only the ten-byte bridge spxtime.c needs.

SECTION code_user

PUBLIC ____sdcc_2_copy_src_mhl_dst_bcix
EXTERN ____sdcc_2_copy_src_mhl_dst_deix

____sdcc_2_copy_src_mhl_dst_bcix:
    push de
    ld e, c
    ld d, b
    call ____sdcc_2_copy_src_mhl_dst_deix
    pop de
    ret
