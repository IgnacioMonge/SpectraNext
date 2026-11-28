# RAW socket capability probe

First hardware discriminator for an ICMP diagnostic: can the current cartridge
firmware allocate the SDK's inherited `SOCK_RAW=3`? This is an experiment, not
a new supported driver API or a ping implementation.

Build and run the focused mocked checks:

```text
make -C driver raw-proof
```

The probe links the unchanged canonical ROM bridge.
It detects SpectraNext, requires controller state 2/WiFi state 3,
opens and closes a UDP socket as a positive control, then requests RAW type 3
with protocol 1 in DE. It records carry and A
and closes only successfully allocated descriptors. A failed
control or close stops the experiment. No packet is sent, no blocking receive
is called, and no WiFi setting, file, flash or firmware is changed.

Protocol 1 is an experimental argument: the original Spectranet ROM ignores
it, and RAW allocation does not prove that ICMP is selected or usable.

Publish `driver/build/raw-proof.tap` as `RAWPROBE.TAP` on your
[TNFS server](../../docs/toolchain.md#tnfs-normal-hardware-transport).
Select its mount on the Spectrum and load the TAP.

```text
%tapein "RAWPROBE.TAP"
LOAD ""
```

Record a photo of the complete result plus the exact cartridge firmware and
TAP SHA-256. `RAWPROBE DONE` means the program finished, including negative
capability results. Interpret the screen as follows:

- `CONTROL FAILED`: inconclusive; no RAW request was made.
- `RAW REJECTED`: this RAW request was rejected after a working UDP control.
  Retain the ROM error; do not infer hardware incapability.
- `RAW OPENED - ICMP NOT PROVEN`: allocation succeeded, but protocol selection
  and a bounded echo request/reply test are still required before adding Ping.
- `... CLOSE FAILED`: cleanup was not confirmed; do not repeat the probe in
  that session or infer RAW support from it.

ROM calls are synchronous. If the screen stops at an `OPEN ...` or `CLOSE ...` line and never
reaches `RAWPROBE DONE`, capture that screen: the probe cannot impose a timeout
inside the mapped firmware call. The explicit stage remains visible.

Host mocks check sequencing, requested arguments, error handling and descriptor
ownership. Emulator results do not certify the installed cartridge firmware.
FuseX 1.8.0-fusex-0.7 boots the TAP and completes the UDP control, but reports
`unsupported mode 0x03 set on socket 0` at RAW allocation without reaching
`RAWPROBE DONE`. This is an incomplete emulator run, not a RAW capability
result.

The physical cartridge completed the allocation probe:
controller `2`, WiFi `3`; UDP open `CF=0 A=16`, close `CF=0 A=00`;
RAW open `CF=0 A=16`, close `CF=0 A=13`; `RAWPROBE DONE` and return to BASIC.
This proves allocation and closure for that cartridge session only. ICMP
selection, sending and receiving remain unproven. TAP SHA-256:
`8900647b65452cbd333bce06e23d41822ab5428b07aa29c24da3c8ed0815b9c1`.
Evidence image SHA-256:
`803cbfa8b2ab0b8a4276db5d87d2ae770dff9e553c2b5ef742bd4f5b50af0ead`.

References: [SDK socket types](https://github.com/spectranext/spectranext-sdk/blob/0a7b10e6c3ce4e92ad4a3150366f04d136ada6c4/include/sys/socket.h),
[documented socket API](https://docs.spectranext.net/development/socket-apis),
[original allocation routine](https://github.com/spectrumero/spectranet/blob/12c167d99e1fd5bfd04f50da6cf4a062285e138b/rom/w5100_sockalloc.asm).
