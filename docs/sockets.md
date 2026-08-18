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
| `POLL` | `$3E1E` | HLCALL | `DE` → list of fds, `B` = count | `A` = fd, flags in `B`; Z = idle |
| `POLLALL` | `$3E21` | HLCALL | — | `A` = first ready fd, flags in `C`; Z = none |
| `POLLFD` | `$3E24` | HLCALL | `A` = fd | Z if idle; flags in **C** |
| `GETHOSTBYNAME` | `$3E27` | IXCALL | `HL` = NUL hostname or dotted IP, `DE` → 4 bytes | 4-byte **big-endian** IPv4 at `(DE)` |

`SENDTO` `$3E18` and `RECVFROM` `$3E1B` are UDP, via IXCALL. Use the
wiki pages if UDP is required. TCP is `SOCKET` / `BIND` / `LISTEN` /
`ACCEPT` / `CONNECT` / `SEND` / `RECV`.

C names for the same ROM: `sockclose` (not `close`), `poll_fd`.

## POLL flags

Same bits in asm `C` and C `revents`:

| Symbol | Value | Meaning |
| --- | --- | --- |
| `POLLCON` | 1 | The emulated `Sn_IR.CON` bit is set for a listening socket. On original hardware this precedes `ACCEPT`; on the tested Spectranext firmware it does not make `ACCEPT` return. |
| `POLLHUP` | 2 | Peer closed. |
| `POLLIN` | 4 | Data ready. `RECV` will not block for that data. |
| `POLLNVAL` | 128 | Poll error. |

`RECV` blocks. Call `POLLFD` (or `POLLALL`) first if the program must
keep running.

`POLLFD` only reads these registers; it does not clear or consume `POLLCON`.
The original `ACCEPT` does not inspect `POLLCON`: it spins on `Sn_SR` until
ESTABLISHED or CLOSE_WAIT.

## Spectranext inbound limitation (measured 2026-08-18)

On the tested Spectranext hardware a host completed the TCP handshake and
`POLLFD` reported `POLLCON`, but ROM `ACCEPT` never returned. The same happened
when `ACCEPT` was entered before the host connected, proving that polling did
not cause the block. Treating the listener fd as the data socket also failed:
data did not become readable while the peer remained open.

A Windows-hosted register snapshot then measured the same listener bank at
`Sn_SR=$14` before the handshake and `Sn_IR=$01`, `Sn_SR=$17` while the peer
was held open. This refutes the missing-transition hypothesis: the emulated
register is correct outside `F_accept`. The remaining defect is narrowed to
the ROM accept path or its closed-loop observation of `Sn_SR`. Because the
safe snapshot deliberately does not call ROM `ACCEPT`, it does not establish
whether the peer host contributed to the earlier Mac-hosted hard lock. The v0
driver therefore still refuses `spxn_accept` without calling the ROM. Inbound
TCP is unsupported; outbound TCP is hardware-proven.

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

Do not run that sequence through v0 on Spectranext: the `ACCEPT` step is the
known hard lock above.

Connect:

```
GETHOSTBYNAME(name, ip4_be)
SOCKET(SOCK_STREAM) → fd
CONNECT(fd, ip4_be, port)      ; BC = port, host order
POLLFD / SEND / RECV
CLOSE(fd)
```

Sockets are not closed when the program returns to BASIC. Close them.

Concurrent sockets are limited. One TCP connection is the intended
use for a comms layer.

## Byte order

| API | IPv4 | Port |
| --- | --- | --- |
| `GETHOSTBYNAME` | 4 bytes big-endian at `(DE)` | — |
| `CONNECT` | 4 bytes big-endian at `(DE)` | `BC` host order |
| `BIND` | local IP implicit | 16-bit value in `DE`; ROM writes `D` then `E` |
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
