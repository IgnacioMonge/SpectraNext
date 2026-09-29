# Socket ABI

This is the ROM jump table. File descriptor is an 8-bit handle in
**A**. It is never in `HL`.

C `libsocket` is a wrapper with a different calling convention. The
ROM contract below is what assembly (and any shim) must use.

## Invoke

```asm
    ld   hl, SOCKET
    call HLCALL          ; $3FFA
    jr   c, error        ; A = error code
```

`GETHOSTBYNAME`, `SENDTO`, and `RECVFROM` use `IXCALL` (`$3FFD`) with
the target in `IX`.

Carry set means error. After `HLCALL`/`IXCALL` the cart is paged out.

## Calls

| Call | Addr | Via | In | Out (success) |
| --- | --- | --- | --- | --- |
| `SOCKET` | `$3E00` | HLCALL | `C` = `SOCK_STREAM` (TCP) or `SOCK_DGRAM` (UDP) | `A` = fd |
| `CLOSE` | `$3E03` | HLCALL | `A` = fd | — |
| `LISTEN` | `$3E06` | HLCALL | `A` = fd | — |
| `ACCEPT` | `$3E09` | HLCALL | `A` = listen fd | `A` = new connection fd. The original ROM spins until the listener's `Sn_SR` is `$17` (ESTABLISHED) or `$1C` (CLOSE_WAIT). |
| `BIND` | `$3E0C` | HLCALL | `A` = fd, `DE` = 16-bit port value; the ROM copies `D` to the high byte and `E` to the low byte | — |
| `CONNECT` | `$3E0F` | HLCALL | `A` = fd, `DE` → 4-byte **big-endian** IPv4, `BC` = port in host order | — |
| `SEND` | `$3E12` | HLCALL | `A` = fd, `DE` = buf, `BC` = len | `BC` = bytes sent |
| `RECV` | `$3E15` | HLCALL | `A` = fd, `DE` = buf, `BC` = max | `BC` = bytes received. **Blocks until data.** |
| `SENDTO` | `$3E18` | IXCALL | `A` = fd, `DE` = buf, `BC` = len, `HL` → 8-byte UDP endpoint | `BC` = bytes sent |
| `RECVFROM` | `$3E1B` | IXCALL | `A` = fd, `DE` = buf, `BC` = max, `HL` → 8-byte UDP endpoint | `BC` = bytes received; endpoint is replaced with the source. **Blocks until data.** |
| `POLL` | `$3E1E` | HLCALL | `DE` → list of fds, `B` = count | `A` = fd, flags in `B`; Z = idle |
| `POLLALL` | `$3E21` | HLCALL | — | `A` = first ready fd, flags in `C`; Z = none |
| `POLLFD` | `$3E24` | HLCALL | `A` = fd | Z if idle; flags in **C** |
| `GETHOSTBYNAME` | `$3E27` | IXCALL | `HL` = NUL hostname or dotted IP, `DE` → 4 bytes | 4-byte **big-endian** IPv4 at `(DE)` |

The UDP endpoint layout, bound from the stock ROM on 2026-08-19, is:

| Offset | Width | Meaning |
| --- | --- | --- |
| 0 | 4 | IPv4, big-endian/network order |
| 4 | 2 | remote/source port, host-order `uint16_t` in RAM |
| 6 | 2 | local port, host-order `uint16_t` in RAM; zero on SENDTO selects an ephemeral port |

The ROM rejects UDP payload lengths of 2048 bytes or more. `RECVFROM`, like
`RECV`, is blocking; use `POLLFD` and require `POLLIN` first. TCP remains
`SOCKET` / `BIND` / `LISTEN` / `ACCEPT` / `CONNECT` / `SEND` / `RECV`.

The portable C TCP API is narrower than the 16-bit ROM word: its signed
`int16_t` result makes `len/max <= 32767` a caller precondition. UDP is already
bounded to 2047. The fixed ROM contract guarantees returned byte counts do not
exceed the request; the C wrappers also reject an over-count with `SPXN_EPROTO`
before stream helpers advance a buffer.

C names for the same ROM: `sockclose` (not `close`), `poll_fd`.

## POLL flags

Same bits in asm `C` and C `revents`:

| Symbol | Value | Meaning |
| --- | --- | --- |
| `POLLCON` | 1 | The emulated `Sn_IR.CON` bit is set for a listening socket. It reports the handshake but does not itself create a connected driver state. |
| `POLLHUP` | 2 | Peer closed. |
| `POLLIN` | 4 | Data ready. `RECV` will not block for that data. |
| `POLLNVAL` | 128 | Poll error. |

`RECV` blocks. Call `POLLFD` (or `POLLALL`) first if the program must
keep running.

`POLLFD` only reads these registers; it does not clear or consume `POLLCON`.
The original `ACCEPT` does not inspect `POLLCON`: it spins on `Sn_SR` until
ESTABLISHED or CLOSE_WAIT.

## Spectranext inbound proof (measured 2026-08-18)

Earlier Mac-hosted runs completed the TCP handshake and reported `POLLCON`, but
ROM `ACCEPT` did not return, both after polling and when entered before the
peer connected. Treating the listener fd as the data socket also failed.

A later Windows run removed the ambiguous harness paths. Production LISTEN
returned public fd `$16`; a unique hardware bank `$15` was observed first at
`IR=$00 SR=$14`, then at `IR=$01 SR=$17` with the peer held open. The proof
entered real ROM `ACCEPT` immediately from that state and the border changed
yellow to green, which is reachable only after HLCALL returned. Therefore the
general hypothesis that Spectranext ROM `ACCEPT` cannot return is false; the
earlier Mac result depended on a still-unisolated host or harness difference.

The following VFS rewrite failed and changed the border to red, leaving the
PRE trace intact. A second bounded proof used distinct return/data files. On a
clean connection it recorded listener fd `$16`, returned fd `$17`, `POLLIN`,
`RECV 'Q'`, and `SEND 'R'`; the host received `R`. Inbound and outbound TCP are
therefore hardware-proven. Normal `spxn_accept` uses the returned fd as the
connected stream.

## Sequences

Reference listen sequence on original Spectranet hardware:

```
SOCKET(SOCK_STREAM) → listen_fd
BIND(listen_fd, port)          ; port in DE, host order
LISTEN(listen_fd)
POLLFD(listen_fd) until POLLCON
ACCEPT(listen_fd) → conn_fd
SEND / RECV on conn_fd
CLOSE(conn_fd)
CLOSE(listen_fd) on exit
```

This sequence is hardware-proven. Keep the listener fd distinct from the fd
returned by `ACCEPT`; data calls use only the returned fd.

`spxn` serves one peer, so `spxn_accept` closes `listen_fd` right after a
successful `ACCEPT`. The ROM re-arms the listener fd on a fresh socket bound
to the same port; left open it would complete a second peer's handshake that
nothing services, and hold the port and a socket bank until the next close.

Connect:

```
GETHOSTBYNAME(name, ip4_be)
SOCKET(SOCK_STREAM) → fd
CONNECT(fd, ip4_be, port)      ; BC = port, host order
POLLFD / SEND / RECV
CLOSE(fd)
```

TLS 1.2 client connect is the same stream after a stricter setup sequence:

```
GETHOSTBYNAME(hostname, ip4_be)  ; populates controller DNS/SNI cache
SOCKET(SOCK_STREAM) → fd
CONNECT(fd, ip4_be, 443)        ; controller performs TLS + CA/SNI checks
POLLFD / SEND / RECV            ; plaintext at the Z80 boundary
CLOSE(fd)
```

Do not separate the resolve from the port-443 connect or substitute a raw IP:
the hostname is required for SNI and certificate validation. The public
wrapper is `spxtls_connect(hostname)`; it then shares the normal
`spxn_poll/send/recv/close` state machine. TLS is client-only and fixed to 443.

Sockets are not closed when the program returns to BASIC. Close them.

Concurrent sockets are limited. One TCP connection is the intended
use for a comms layer.

## Byte order

| API | IPv4 | Port |
| --- | --- | --- |
| `GETHOSTBYNAME` | 4 bytes big-endian at `(DE)` | — |
| `CONNECT` | 4 bytes big-endian at `(DE)` | `BC` host order |
| `BIND` | local IP implicit | 16-bit value in `DE`; ROM writes `D` then `E` |
| `SENDTO` / `RECVFROM` endpoint | 4 bytes big-endian at `HL+0` | host-order words at `HL+4` and `HL+6` |
| `$3EF0` op 0 and op 5 | 4 bytes **host** order at `(DE)` | — |

Do not pass `$3EF0` IPv4 buffers to `CONNECT` without converting to
big-endian. `GETHOSTBYNAME` already matches `CONNECT`.

## Not sockets

VFS `OPEN` (`$3EB1`) returns a file fd in **A**, and `OPENDIR`
(`$3EAE`) a dir handle in **A** — the same register and width as a
socket fd, in a different namespace. `CLOSE` (`$3E03`) closes sockets;
`VCLOSE` (`$3ED2`) closes files. Crossing them is a bug the ROM cannot
catch. Full table: `storage.md`.

(The C wrappers return their result in `HL` because that is the SDCC
convention, not because the ROM does.)
