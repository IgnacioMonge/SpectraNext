# Conditional ICMP echo probe

`make -C driver icmp-proof` runs host checks and builds `build/icmp-proof.tap`.
This standalone experiment follows a physical RAW allocation/close success
recorded in `../raw_proof/README.md`; it adds no supported driver API.

Before sending, the probe reads MR, SR and PROTO in each of the four emulated
W5100 banks, opens RAW with `C=3, DE=1`, then reads the same registers again.
It sends only if exactly one bank changed, that bank was closed (`SR=00`),
and it now advertises RAW (`MR & 0F=03, SR=32`) with ICMP (`PROTO=01`).
The snapshot reuses the canonical register-window paging discipline and
performs no register writes. No fd-to-bank map is assumed.

If the mode is unconfirmed, it reports the before/after register triples,
closes the allocated descriptor and returns without sending. This does not
establish that the controller itself cannot implement ICMP; the selection
contract is still unproven. The original Spectranet ROM ignores the protocol
argument, so successful allocation alone was insufficient evidence.

When the mode is confirmed, the probe sends one 16-byte ICMP Echo Request to
`192.0.2.1`, the current development LAN gateway. That gateway answered an
ordinary PC ping before this experiment. This address is specific to this
test network, not a driver default. It polls for 250 ROM frames (normally
five seconds), receives only after POLLIN and closes its own descriptor on
every returned path. Synchronous firmware calls can still block; the screen
prints the current stage before entering them.
The probe explicitly enables ROM interrupts through `CRT_ENABLE_EIDI=03`;
the build checks that setting because the frame counter and HALT need it.

`ICMP ECHO VERIFIED` requires a valid Echo Reply checksum, identifier, sequence
and payload, plus the correct source address. Accepted framing is either a
W5100 six-byte source/length header or a validated IPv4 header. Bare ICMP has
no verifiable source and is not accepted. Unknown input is displayed as length
and initial bytes, not searched for a plausible reply. No reply or an
unmatched reply is inconclusive, not proof that ping is impossible.

Serve it as `/diagnostics/ICMPTEST.TAP` beside the existing resource (diagnostic
files stay in a subdirectory so the generated installer root remains intact).
From BASIC with that TNFS mount selected:

```text
%tapein "/diagnostics/ICMPTEST.TAP"
LOAD ""
```

Capture the full screen, including the register table and final close result.
`ICMPPROBE DONE` means execution returned; only `ICMP ECHO VERIFIED` proves an
echo exchange. Host mocks and checksums do not prove cartridge behavior.
FuseX cannot execute the RAW path (unsupported socket mode `03`); no successful
emulator echo is claimed. Physical execution of this new probe is pending.

Sources: [original socket allocation](https://github.com/spectrumero/spectranet/blob/12c167d99e1fd5bfd04f50da6cf4a062285e138b/rom/w5100_sockalloc.asm),
[original send/receive](https://github.com/spectrumero/spectranet/blob/12c167d99e1fd5bfd04f50da6cf4a062285e138b/rom/w5100_rxtx.asm),
[WIZnet IPRAW framing](https://github.com/Wiznet/ioLibrary_Driver/blob/master/Ethernet/socket.c),
[ICMP Echo](https://www.rfc-editor.org/rfc/rfc792).
