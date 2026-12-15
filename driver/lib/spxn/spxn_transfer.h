#ifndef SPXN_TRANSFER_H
#define SPXN_TRANSFER_H

/* Local to the send/recv translation unit. Direct builds share this tail,
   and either archive member still links on its own. HL = ROM entry,
   DE = buffer, BC = count. Both callers have already removed their args. */
static void spxn_transfer(void) __naked
{
    __asm
        ld a, (_spxn_private_conn_fd)
        ld (_spxn_regs), a
        ld (_spxn_regs + 3), de
        ld (_spxn_regs + 1), bc
        push bc
        call _spxn_rom_hlcall
        pop de
        ld hl, SPXN_EROM
        ret c

        ld hl, (_spxn_regs + 1)
        ld a, e
        sub l
        ld a, d
        sbc a, h
        ret nc
        ld hl, SPXN_EPROTO
        ret
    __endasm;
}

#endif
