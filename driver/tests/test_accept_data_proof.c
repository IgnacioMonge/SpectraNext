/* Host gate for the exact ACCEPT -> POLL -> RECV/SEND driver path. */

#include "fake_rom.h"
#include "../accept_data_proof/accept_data_proof.h"

#include <assert.h>
#include <stdio.h>

static void push(struct rom_step step)
{
    fake_rom_expect(step);
}

int main(void)
{
    struct rom_step step = { 0 };
    char byte = 0;

    fake_rom_reset(1);
    step.addr = ROM_SOCKET;
    step.out_a = 0x16;
    push(step);
    step = (struct rom_step){ 0 };
    step.addr = ROM_BIND;
    step.check_a = 1;
    step.want_a = 0x16;
    push(step);
    step.addr = ROM_LISTEN;
    push(step);
    assert(spxn_listen(2000) == SPXN_OK);
    assert(spxn_proof_listen_fd() == 0x16);

    step = (struct rom_step){ 0 };
    step.addr = ROM_ACCEPT;
    step.check_a = 1;
    step.want_a = 0x16;
    step.out_a = 0x23;
    push(step);
    /* One connection: accept releases the ROM's replacement listener. */
    step = (struct rom_step){ 0 };
    step.addr = ROM_CLOSE;
    step.check_a = 1;
    step.want_a = 0x16;
    push(step);
    assert(spxn_accept() == SPXN_OK);
    assert(spxn_proof_conn_fd() == 0x23);

    step = (struct rom_step){ 0 };
    step.addr = ROM_POLLFD;
    step.check_a = 1;
    step.want_a = 0x23;
    step.out_bc = SPXN_POLLIN;
    push(step);
    assert(spxn_poll() == SPXN_POLLIN);

    step = (struct rom_step){ 0 };
    step.addr = ROM_RECV;
    step.check_a = 1;
    step.want_a = 0x23;
    step.out_bc = 1;
    push(step);
    assert(spxn_recv(&byte, 1) == 1);

    step = (struct rom_step){ 0 };
    step.addr = ROM_SEND;
    step.check_a = 1;
    step.want_a = 0x23;
    step.out_bc = 1;
    push(step);
    assert(spxn_send("R", 1) == 1);
    assert(fake_rom_drained());

    printf("accept data path host gate holds\n");
    return 0;
}
