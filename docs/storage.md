# Storage (VFS)

Sockets are `sockets.md`. This is the file side of the same jump table.
It is the **only** persistence a program on this cart has: there is no
esxDOS and no SD card (`identity.md`). XFS layers and mount slots are
`cart.md`; the ROM calls are here.

## Trap: three handle namespaces, all 8-bit in A

| Handle | Opened by | Closed by |
| --- | --- | --- |
| socket fd | `SOCKET` `$3E00` | `CLOSE` `$3E03` |
| file fd | `OPEN` `$3EB1` | `VCLOSE` `$3ED2` |
| dir handle | `OPENDIR` `$3EAE` | `CLOSEDIR` `$3EDB` |

Same register, same width, different namespace. `CLOSE` on a file fd or
`VCLOSE` on a socket fd is a bug the ROM cannot catch. A port that
mixes UART code and esxDOS code into one driver must keep the two
handle stores separate.

## Calls

Addresses from `spectranet.inc`. Registers from `rom/vfsinterface.txt`.
Carry set = error, code in `A`. Invoke through `HLCALL` (`$3FFA`), or
`IXCALL` (`$3FFD`) for the `IX`-argument calls, as in `sockets.md`.

| Call | Addr | In | Out (carry clear) |
| --- | --- | --- | --- |
| `MOUNT` | `$3EA8` | `IX` → 10-byte mount struct, `A` = slot 0–3 | Z and C reset. Z set, C reset = protocol unknown |
| `UMOUNT` | `$3EAB` | `A` = slot | — |
| `OPENDIR` | `$3EAE` | `HL` = path | `A` = dir handle |
| `OPEN` | `$3EB1` | `HL` = path; on Spectranext, `DE` = complete 16-bit flags word (see below) | `A` = file fd |
| `UNLINK` | `$3EB4` | `HL` = path | — |
| `MKDIR` | `$3EB7` | `HL` = path | — |
| `RMDIR` | `$3EBA` | `HL` = path | — |
| `SIZE` | `$3EBD` | `A` = mount point | — |
| `FREE` | `$3EC0` | `A` = mount point | — |
| `STAT` | `$3EC3` | `HL` = path, `DE` = result buffer | struct at `(DE)` |
| `CHMOD` | `$3EC6` | `HL` = path, `DE` = file mode | — |
| `READ` | `$3EC9` | `A` = fd, **`DE`** = buffer, `BC` = max | `BC` = bytes read |
| `WRITE` | `$3ECC` | `A` = fd, **`HL`** = buffer, `BC` = len | `BC` = bytes written |
| `LSEEK` | `$3ECF` | `A` = fd, offset/whence **unverified** | — |
| `VCLOSE` | `$3ED2` | `A` = fd | — |
| `VPOLL` | `$3ED5` | **unverified** | — |
| `READDIR` | `$3ED8` | `A` = dir handle, `DE` = entry buffer | entry at `(DE)`, layout **unverified** |
| `CLOSEDIR` | `$3EDB` | `A` = dir handle | — |
| `CHDIR` | `$3EDE` | `HL` = path | — |
| `GETCWD` | `$3EE1` | `DE` = buffer | NUL path at `(DE)` |
| `RENAME` | `$3EE4` | — (**unverified**) | — |
| `SETMOUNTPOINT` | `$3EE7` | `A` = slot (**unverified**) | — |
| `FREEMOUNTPOINT` | `$3EEA` | — (**unverified**) | — |
| `RESALLOC` | `$3EED` | — (**unverified**) | — |

`READ` takes the buffer in `DE`; `WRITE` takes it in `HL`. Not a typo.
A shim that passes one pointer to both is wrong on one of them.

`$3EF0` (`SPECTRANEXT`, `cart.md`) is the slot after `RESALLOC`. Both
tables come from the same jump table; nothing sits between them.

## `OPEN` flags and modes

The original `vfsinterface.txt` describes `D` = flags and `E` = mode, while
`fcntl.inc` defines POSIX-shaped flags wider than eight bits:

```
O_RDONLY  0x0001    O_EXEC    0x0004    O_CREAT  0x0100
O_WRONLY  0x0002    O_APPEND  0x0008    O_TRUNC  0x0200
O_RDWR    0x0003    O_ACCMODE 0x0003    O_EXCL   0x0400
```

The 2026-08-18 Spectranext hardware run resolved the ambiguity for this
target: creation/truncation works when the complete 16-bit flags word is
passed in `DE`. The discarded encoding (`D` = low flags byte, `E` = mode)
did not create the file. There is therefore no separate mode value in the
working Spectranext encoding. `spxf_open(path, flags, mode)` preserves its
public signature but ignores `mode` and passes all 16 flag bits in `DE`;
assembly and `spxf_open_raw()` must do the same.

## `STAT` buffer and file mode

`stat.inc`:

```
STAT_MODE  0x00   STAT_ATIME    0x0A
STAT_UID   0x02   STAT_MTIME    0x0E
STAT_GID   0x04   STAT_CTIME    0x12
STAT_SIZE  0x06   STAT_STRINGS  0x16
```

`STAT_SIZE` is 4 bytes. The three time fields are 4 bytes each. Nothing
in these sources says whether the cart writes a real wall-clock value
into `STAT_MTIME`, and no other surface reports time to the Z80 (checked
2026-08-17: `api/syscalls`, `api/basic`, `api/ports`, the docs index,
and `spectranet.inc`). If `STAT_MTIME` is real it is the only clock a
program can read without opening a socket. Probe it before relying on
it (`porting.md`, question 2).

`STAT_MODE` uses `S_IF*` bits: `S_IFREG`
`0x8000`, `S_IFDIR` `0x4000`, `S_IFLNK` `0xA000`, `S_IFSOCK` `0xC000`,
mask `S_IFMT` `0xF000`. Permission bits are the usual `S_IRUSR`
`0x0100` … `S_IXOTH` `0x0001`.

`S_IFREG` `0x8000` is the same value as the XFS commit flag `32768` in
`cart.md`. Commit is `CHMOD` with that bit; it is not a stat result.
Read the flag from the SDK header rather than reusing `S_IFREG`.

## Limits and rules

- Four VFS handles open at once (`cart.md`). Files and directories
  share that budget.
- Four mount slots, 0–3. Slot 0 is `xfs://ram/` at boot.
- HTTP(S) mounts are **read-only**. Overlays, atlases, and data files
  can live there; config and saved games cannot.
- New files land in the RAM layer and die on power-off until
  committed (`spx commit`, `fscommit()`, or `CHMOD` with the commit
  flag).
- Paths carry no `0:` prefix. `%fs n` selects a slot, it does not
  mount.
- Writes go to the **current slot**. Selecting a network mount and then
  saving sends the file to that server, and an XFS commit
  (`%chmod name, 32768`) aimed at a TNFS server just times out. Select
  the target slot before writing.
- Buffers passed to `READ` / `WRITE` follow the same rule as socket
  buffers: Spectrum RAM, `$4000+`, never the cart window
  `$0000–$3FFF` (`driver.md`).
- Foreground only. Not from an ISR, not from NMI.
- `READ` / `WRITE` wrapper counts are limited to 32767; larger requests return
  `SPXN_ECOUNT` before ROM I/O because the public result is `int16_t`.
- Every public VFS operation first requires `detect == 1`; without the cart
  it returns `SPXN_ENOTSUP` without entering the jump table.

## Ours

`driver/spxf.c` implements this surface: open, read, write, close,
unlink, commit and stat, plus a handle count so a fifth open is refused
here rather than by the ROM, and `spxf_close_all()` for a clean exit.
Host tests assert on the registers, because a shim that passes the buffer
in DE to `WRITE` compiles and looks right.

`spxf_open_raw()` hands the proven 16-bit flags word in `DE` untouched. ROM
carry errors from VFS update the same `spxn_rom_error()` diagnostic byte as
socket errors, including cleanup failures observed by `spxf_close_all()` even
though it still releases local ownership of every handle.

## Not files

Socket fds, `POLL` flags, and byte order are `sockets.md`. `$3EF0`
Wi-Fi and DNS are `cart.md`.
