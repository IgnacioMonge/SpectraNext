# Driver (ours)

Not vendor documentation. Device facts stay in the other `docs/`
files. This is the contract a comms module in this tree must keep.

Status: **specified**. No code yet.

## Layer

Replaces UART + ESP-AT as one capability. Same dependency position.
Does not imitate the UART API.

```
application / session / protocol     each program
        |
framing (lines, MQTT, …)             each program
        |
cart driver                          one TCP, jump table
        |
ROM jump table
```

The driver owns detect, DNS, listen / accept / connect, poll, send,
recv, close, and the two internal fds.

The driver does not own MQTT, game wire, chat, reconnection policy,
`+IPD`, UART, NextRegs, or an RX ring.

It does not own **files** either. VFS is a separate surface with its
own handles (`storage.md`); a storage shim, if a port needs one, is a
sibling of this driver, not a member of it.

`link.h` (and every other app transport) stays **above** this driver.
Its *responsibility* does not move. Its *implementation* cannot stay
as-is: UART, AT, ESP timing, and “one send writes the whole buffer”
all go away.

## Layout

```
C:\dev\SpectraNext\
  driver\          this module
  <app>\           one program per folder, links driver/
```

Do not add a Spectranext backend inside Mirror Shift, NetChessZX, or
any other existing tree. No vtables. No UART dual-stack. A second
shared piece is extracted only after two ports show real duplication.

## Target

v0 supports **Spectranext only** (`detect == 1`).

| `detect` | Meaning |
| --- | --- |
| `1` | Spectranext. Supported. |
| `0` | Classic Spectranet seen. Not a supported target. `connect` / `listen` return `SPXN_ENOTSUP`. |
| `-1` | No cartridge. Same: no TCP. |

Do not advertise classic Spectranet compatibility until a TAP has
been run on that hardware.

## State

One connection. Fds are private. The application never sees them.

```
CLOSED ──listen──► LISTENING ──accept──► CONNECTED
CLOSED ──connect─► CONNECTED
any    ──close───► CLOSED
```

v0 **closes the listener after a successful `ACCEPT`**. `poll` then
always refers to the connection. A later session calls `listen`
again.

Illegal calls return `SPXN_EBADSTATE` and change nothing:

| Call | Legal in |
| --- | --- |
| `listen`, `connect` | `CLOSED` |
| `accept` | `LISTENING` (and only after `POLLCON`) |
| `send`, `recv` | `CONNECTED` |
| `poll` | `LISTENING` or `CONNECTED` |
| `close`, `detect`, `resolve` | any |

## Errors and rollback

C uses `int16_t`. `0` is success except `detect`, `poll`, `send`, and
`recv` (see each call). Negative is an error.

| Code | Value | Meaning |
| --- | --- | --- |
| `SPXN_OK` | `0` | Success |
| `SPXN_EROM` | `-1` | Jump table returned carry |
| `SPXN_EBADSTATE` | `-2` | Wrong state |
| `SPXN_EPORT` | `-3` | Forbidden destination port |
| `SPXN_ENOTSUP` | `-4` | Not Spectranext, or API not in v0 |
| `SPXN_EPOLLIN` | `-5` | `recv` without `POLLIN` |

If `SOCKET` succeeds and a later `BIND`, `LISTEN`, or `CONNECT`
fails, the driver `CLOSE`s that fd before returning. No leaked
handle.

`close` is valid from every state, including `CLOSED`. It closes
whichever of listen-fd and conn-fd are open, then enters `CLOSED`.
A failed `CLOSE` from the ROM still forgets the fd: the handle is
unusable and must not be reused.

## Stream

`send` may return `0 … len`. A short send is success, not an error.
The application adapter must finish the remainder.

`recv` is called only when `poll` has `POLLIN`. Otherwise the driver
returns `SPXN_EPOLLIN` and does **not** call `RECV` (which blocks).

If `poll` returns `POLLIN|POLLHUP`, drain with `recv` first, then
treat hangup. Do not `close` while unread data is flagged.

`accept` is called only when `poll` has `POLLCON`. Otherwise
`SPXN_EBADSTATE` (do not call blocking `ACCEPT`).

## Ports

`connect` is raw TCP. It rejects destination **22** always, and
**443** on Spectranext (`SPXN_EPORT`).

TLS on 443 is a later, explicit entry. SSH (22) is out.

`listen` binds a local port. Offload is a **destination** feature;
`listen` does not reject 22 or 443.

## Execution

Foreground only. Not from an ISR. Not from NMI. Not reentrant.

`HLCALL` / `IXCALL` page the cart in and `PAGEOUT` on return. The
driver does **not** `PAGEIN` around each public call. After every
public function the cart is out.

Hostname, IPv4 buffer, and send/recv buffers must:

- live in Spectrum RAM, normally `$4000+`
- remain valid for the whole call
- not sit in the cart window `$0000–$3FFF`

The application never pages the cart.

## C / ASM ABI

Toolchain: z88dk SDCC, **IY** frame pointer (same as the existing
titles). Public symbols are the usual SDCC `_name`.

| Rule | Contract |
| --- | --- |
| 0 arguments | Standard C (HL = `int16_t` result) |
| 1 word argument | `__z88dk_fastcall` (value or pointer in HL) |
| 2+ arguments | `__z88dk_callee` (callee pops) |
| Result | `int16_t` in HL |
| IY | Preserved by every public function |
| IX | Saved around every `IXCALL` |
| Alternate set | Not used by the driver |
| Interrupts | Unchanged (no `DI`/`EI` in v0) |

ASM next to the jump table may use carry / `A` as the ROM does. The
C wrapper is the only public convention.

```c
int16_t spxn_detect(void);
int16_t spxn_resolve(const char *name, uint8_t ip4be[4]); /* callee */
int16_t spxn_connect(const uint8_t ip4be[4], uint16_t port); /* callee */
int16_t spxn_listen(uint16_t port); /* fastcall */
int16_t spxn_accept(void);
int16_t spxn_poll(void);
int16_t spxn_send(const void *buf, uint16_t len); /* callee */
int16_t spxn_recv(void *buf, uint16_t max); /* callee */
void    spxn_close(void);
```

`detect` returns `1` / `0` / `-1` as in `cart.md`, not the `SPXN_*`
table.

`resolve` writes four **big-endian** IPv4 bytes (`GETHOSTBYNAME`).
Do not use `$3EF0` op 5 here.

`poll` returns `0` if idle, or the wiki flag bits (`POLLCON=1`,
`POLLHUP=2`, `POLLIN=4`, `POLLNVAL=128`), or a negative `SPXN_*`.
In `LISTENING` it polls the listen fd; in `CONNECTED`, the conn fd.

`send` / `recv` return the byte count (`0…len`) or a negative
`SPXN_*`.

Do not link `libsocket` in v0. The body is an ASM jump-table shim.

## First proof

A TAP that exercises **both** guest and host, not one path:

- `detect == 1`
- `resolve` + `connect`
- `listen` + `POLLCON` + `accept` (listener closed afterwards)
- short `send` (caller retries the tail)
- `POLLIN|POLLHUP` drain then close
- failed `connect` / `listen` leaves `CLOSED` and no extra fd
- `close` twice from `CLOSED`
- `listen` → `close` → `listen` again
- cart paged out after every API return
- size and symbols from the `.map`

Run on FuseX, then on hardware. `spx put` is how the TAP is loaded.
It does not, by itself, prove the driver.

No game, no MQTT, no `link.h` in that TAP.

## After the TAP

One application port, with its **own** adapter on top of this API.
Only after a second port, extract another shared piece if the two
adapters actually duplicate.
