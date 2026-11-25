"""Unpack and disassemble a Spectranext SPECTRAN.EXT firmware image.

Reference material only: the output is regenerated from the vendor image and
is not canon. Format facts and their evidence are in docs/firmware-image.md.

    firmware_ref.py fetch stable|beta [--dir DIR]   download the OTA image
    firmware_ref.py build SPECTRAN.EXT [--out DIR]   unpack and disassemble
    firmware_ref.py diff OLD_DIR NEW_DIR             compare two builds
    firmware_ref.py check BUILD_DIR [--accept]       driver facts vs baseline

`build` needs z88dk-dis (z88dk) and the capstone Python package. `check` exits
1 when a build changes a fact the backend driver depends on.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = ROOT / "build" / "firmware"
MANIFEST_URL = {
    "stable": "https://ota.spectranext.net/ota-updates?did=&fw=",
    "beta": "https://ota.spectranext.net/ota-updates-beta?did=&fw=",
}
USER_AGENT = "spectranext-firmware-ref"

Z80_OFF, Z80_PAGES, APP_OFF = 0x1000, 32, 0x21000
XIP_BASE = 0x10020000  # container offset 0 sits at flash offset 0x20000

# include/spectranet.inc (spectrumero/spectranet) plus the Spectranext call.
JUMP_TABLE = (
    "SOCKET CLOSE LISTEN ACCEPT BIND CONNECT SEND RECV SENDTO RECVFROM POLL "
    "POLLALL POLLFD GETHOSTBYNAME PUTCHAR42 PRINT42 CLEAR42 SETPAGEA SETPAGEB "
    "LONG2IPSTRING IPSTRING2LONG ITOA8 RAND16 REMOTEADDRESS IFCONFIG_INET "
    "IFCONFIG_NETMASK IFCONFIG_GW INITHW GETHWADDR DECONFIG MAC2STRING "
    "STRING2MAC ITOH8 HTOI8 GETKEY KEYUP INPUTSTRING GET_IFCONFIG_INET "
    "GET_IFCONFIG_NETMASK GET_IFCONFIG_GW SETTRAP DISABLETRAP ENABLETRAP "
    "PUSHPAGEA POPPAGEA PUSHPAGEB POPPAGEB PAGETRAPRETURN TRAPRETURN "
    "ADDBASICEXT STATEMENT_END EXIT_SUCCESS PARSE_ERROR RESERVEPAGE FREEPAGE "
    "REPORTERR MOUNT UMOUNT OPENDIR OPEN UNLINK MKDIR RMDIR SIZE FREE STAT "
    "CHMOD READ WRITE LSEEK VCLOSE VPOLL READDIR CLOSEDIR CHDIR GETCWD RENAME "
    "SETMOUNTPOINT FREEMOUNTPOINT RESALLOC SPECTRANEXT"
).split()
Z80_SYMBOLS = {0x3E00 + 3 * i: name for i, name in enumerate(JUMP_TABLE)}
Z80_SYMBOLS.update(
    {
        0x3FF8: "MODULECALL",
        0x3FF9: "PAGEIN",
        0x3FFA: "HLCALL",
        0x3FFD: "IXCALL",
        0x007C: "PAGEOUT",
    }
)
# Where a non-module page runs: $01 in page A (keyboard, 42-column print), $1E at
# $0000 through port $053B (dot-command runtime). $1F is the configuration page.
# Evidence in docs/firmware-image.md.
PAGE_ORG = {0x00: 0x0000, 0x01: 0x1000, 0x1E: 0x0000}
DATA_PAGES = {0x1F}

BASIC_TOKENS = (
    "SPECTRUM|PLAY|RND|INKEY$|PI|FN|POINT|SCREEN$|ATTR|AT|TAB|VAL$|CODE|VAL|LEN|"
    "SIN|COS|TAN|ASN|ACS|ATN|LN|EXP|INT|SQR|SGN|ABS|PEEK|IN|USR|STR$|CHR$|NOT|BIN|"
    "OR|AND|<=|>=|<>|LINE|THEN|TO|STEP|DEF FN|CAT|FORMAT|MOVE|ERASE|OPEN #|CLOSE #|"
    "MERGE|VERIFY|BEEP|CIRCLE|INK|PAPER|FLASH|BRIGHT|INVERSE|OVER|OUT|LPRINT|LLIST|"
    "STOP|READ|DATA|RESTORE|NEW|BORDER|CONTINUE|DIM|REM|FOR|GO TO|GO SUB|INPUT|LOAD|"
    "LIST|LET|PAUSE|NEXT|POKE|PRINT|PLOT|RUN|SAVE|RANDOMIZE|IF|CLS|DRAW|CLEAR|"
    "RETURN|COPY"
).split("|")

ESP_CODE = (
    (0x42000000, 0x42800000),
    (0x4037C000, 0x403E0000),
    (0x50000000, 0x50002000),
)
ESP_DATA = ((0x3C000000, 0x3C800000), (0x3FC80000, 0x3FCE0000))
BI_MARKER, BI_END = 0x7188EBF2, 0xE71AA390
BI_NAMES = {
    0x02031C86: "program_name",
    0x5360B3AB: "sdk_version",
    0x9DA22254: "build_date",
    0xB63CFFBB: "board",
    0x7F8882E1: "boot2",
    0x4275F0D3: "build_type",
    0xA1F4B453: "stdio",
    0x68F465DE: "binary_end",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def cstr(data: bytes, off: int, limit: int = 256) -> str:
    raw = data[off : off + limit]
    return raw.split(b"\0", 1)[0].decode("latin-1")


def printable(data: bytes, addr: int, minimum: int = 4) -> str | None:
    """Text of a NUL-terminated printable string at `addr`, else None."""
    end = data.find(b"\0", addr, addr + 512)
    text = data[addr:end] if end >= 0 else b""
    if len(text) < minimum or any(
        not (32 <= b < 127 or b in (9, 10, 13, 27))
        for b in text  # 27: ESP-IDF log colour
    ):
        return None
    return text.decode("ascii").encode("unicode_escape").decode("ascii")


# --------------------------------------------------------------------- container


def parse_header(data: bytes) -> dict:
    """Validate the MXNS header; its SHA-256 covers the RP2350 image at 0x21000."""
    if data[:4] != b"MXNS":
        raise ValueError("not an MXNS container")
    size, unknown, time_a, time_b = struct.unpack_from("<4I", data, 0x26)
    if len(data) != APP_OFF + size:
        raise ValueError(
            f"size field {size:#x} does not match file length {len(data):#x}"
        )
    if hashlib.sha256(data[APP_OFF:]).digest() != data[6:0x26]:
        raise ValueError("RP2350 image SHA-256 does not match the MXNS header")

    def stamp(t):
        return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    return {
        "format": struct.unpack_from("<H", data, 4)[0],
        "version": cstr(data, 0x36, 0x40),
        "note": cstr(data, 0x76, 0xF8A).strip(),
        "app_sha256": data[6:0x26].hex(),
        "app_size": size,
        "field_0x2a": unknown,
        "timestamps": [stamp(time_a), stamp(time_b)],
    }


# --------------------------------------------------------------------------- Z80


def z80_page_info(page: int, data: bytes) -> dict:
    info = {"page": page, "sha256": sha(data)}
    if data.count(0xFF) == len(data):
        return {**info, "kind": "empty"}
    if page in DATA_PAGES:
        return {**info, "kind": "data"}
    if data[0] == 0xAA:
        reset, mount, ident = (
            struct.unpack_from("<H", data, o)[0] for o in (2, 4, 0xE)
        )
        name = cstr(data, ident - 0x2000, 64) if 0x2000 <= ident < 0x3000 else ""
        return {
            **info,
            "kind": "module",
            "org": 0x2000,
            "id": data[1],
            "name": name,
            "reset": reset,
            "mount": mount,
            "ident": ident,
        }
    return {**info, "kind": "code", "org": PAGE_ORG.get(page, 0x1000)}


def jump_table(rom: bytes) -> list[dict]:
    """Reset maps page 3 in area A and copies $1F00->$3E00 ($F8) and $1FF8->$3FF8 (8)."""
    image = dict(enumerate(rom[3 * 0x1000 + 0xF00 : 3 * 0x1000 + 0xFF8], 0x3E00))
    image.update(enumerate(rom[3 * 0x1000 + 0xFF8 : 4 * 0x1000], 0x3FF8))
    rows = []
    for addr in sorted(a for a in Z80_SYMBOLS if a >= 0x3E00):
        raw = bytes(image.get(a, 0) for a in range(addr, min(addr + 3, 0x4000)))
        kind = {0xC3: "jp", 0xCD: "call"}.get(raw[0]) if len(raw) == 3 else None
        target = struct.unpack_from("<H", raw, 1)[0] if kind else None
        rows.append(
            {
                "name": Z80_SYMBOLS[addr],
                "addr": addr,
                "bytes": raw.hex(),
                "kind": kind,
                "target": target,
            }
        )
    return rows


def controller_ops(data: bytes) -> tuple[int, list[tuple[int, int]]] | None:
    """Find the page $48 gateway: a chain of `cp op / jp z,$2xxx` at $2000.

    Only the RP2350 image is searched: Z80 flash modules have dispatch chains too.
    """
    best = None
    pattern = re.compile(rb"\xfe[\x00-\x40]\xca[\x00-\xff][\x20-\x2f]")
    for match in pattern.finditer(data, APP_OFF):
        start, ops = match.start(), []
        while (
            data[start + 5 * len(ops)] == 0xFE
            and data[start + 5 * len(ops) + 2] == 0xCA
        ):
            entry = start + 5 * len(ops)
            ops.append((data[entry + 1], struct.unpack_from("<H", data, entry + 3)[0]))
        if best is None or len(ops) > len(best[1]):
            best = (start, ops)
    return best if best and len(best[1]) >= 6 else None


def z80_disassemble(binary: Path, org: int, labels: dict[int, str], tool: str) -> str:
    symbols = {**Z80_SYMBOLS, **labels}
    sym = binary.with_suffix(".sym")
    sym.write_text(
        "".join(f"{n} = ${a:04X} ; addr, public\n" for a, n in sorted(symbols.items()))
    )
    out = subprocess.run(
        [tool, "-x", str(sym), "-o", f"0x{org:04x}", str(binary)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    sym.unlink()

    def note(line: str) -> str:  # name immediates such as `ld ix,$3ef0`
        names = [
            symbols[v]
            for v in map(
                lambda h: int(h, 16), re.findall(r"\$(3[ef][0-9a-f]{2})\b", line)
            )
            if v in symbols
        ]
        return f"{line}  ; {', '.join(names)}" if names else line

    return "\n".join(note(line) for line in out.splitlines()) + "\n"


def detokenize(program: bytes) -> str:
    lines, pos = [], 0
    while pos + 4 <= len(program):
        number, length = (
            struct.unpack_from(">H", program, pos)[0],
            struct.unpack_from("<H", program, pos + 2)[0],
        )
        body, pos, text = program[pos + 4 : pos + 4 + length], pos + 4 + length, []
        i = 0
        while i < len(body):
            b = body[i]
            if b == 0x0E:  # hidden 5-byte number
                i += 6
                continue
            if b >= 0xA3:
                text.append(f" {BASIC_TOKENS[b - 0xA3]} ")
            elif 32 <= b < 127:
                text.append(chr(b))
            elif b != 0x0D:
                text.append(f"{{{b:02X}}}")
            i += 1
        lines.append(f"{number} {''.join(text).strip()}")
    return "\n".join(lines) + "\n"


def tap_blocks(tap: bytes) -> list[tuple[dict | None, bytes]]:
    """Pair each TAP data block with its preceding standard header, if any."""
    blocks, pos, header = [], 0, None
    while pos + 2 <= len(tap):
        length = struct.unpack_from("<H", tap, pos)[0]
        block, pos = tap[pos + 2 : pos + 2 + length], pos + 2 + length
        if block[:1] == b"\0" and length == 19:
            kind, name = block[1], block[2:12].decode("latin-1").rstrip()
            size, p1, p2 = struct.unpack_from("<3H", block, 12)
            header = {
                "type": kind,
                "name": name,
                "length": size,
                "param1": p1,
                "param2": p2,
            }
            continue
        blocks.append((header, block[1:-1]))
        header = None
    return blocks


# ------------------------------------------------------------------ filesystems


def romfs_entries(data: bytes) -> list[dict]:
    """Embedded file table: 0xD0-byte entries (dir[128], name[64], type, off, size, mtime)."""
    hits = []
    for match in re.finditer(rb"/[ -~]{0,126}\x00", data):
        start = match.start()
        typ = (
            struct.unpack_from("<I", data, start + 0xC0)[0]
            if start + 0xD0 <= len(data)
            else 0
        )
        if typ in (1, 2) and 32 <= data[start + 0x80] < 127 and data[start + 0xBF] == 0:
            hits.append(start)
    starts = set(hits)

    def run_length(head: int) -> int:
        count = 0
        while head + count * 0xD0 in starts:
            count += 1
        return count

    heads = [h for h in hits if h - 0xD0 not in starts]
    if not heads:
        return []
    table = max(heads, key=run_length)
    count = run_length(table)
    rows = []
    for i in range(count):
        e = table + i * 0xD0
        typ, off, size, mtime = struct.unpack_from("<4I", data, e + 0xC0)
        rows.append(
            {
                "dir": cstr(data, e, 0x80),
                "name": cstr(data, e + 0x80, 0x40),
                "type": typ,
                "offset": off,
                "size": size,
                "mtime": mtime,
            }
        )
    base = table + count * 0xD0
    for row in rows:
        row["container_offset"] = base + row["offset"]
    return rows


def spiffs_files(data: bytes) -> list[dict]:
    """SPIFFS objects (256-byte pages, 5-byte page headers) as written by mkspiffs."""
    header = re.compile(
        rb"[\x00-\xff][\x80-\xff]\x00\x00\xf8[\x00-\xff]{3}[\x00-\xff]{4}\x01/"
    )
    heads = {}
    for match in header.finditer(data):
        page = match.start()
        oid = struct.unpack_from("<H", data, page)[0] & 0x7FFF
        size = struct.unpack_from("<I", data, page + 8)[0]
        heads[oid] = (page, size, cstr(data, page + 13, 64))
    if not heads:
        return []
    align = next(iter(heads.values()))[0] % 256
    lo = max(0, min(p for p, _, _ in heads.values()) - 0x40000)
    hi = min(len(data), max(p for p, _, _ in heads.values()) + 0x40000)
    spans: dict[int, dict[int, bytes]] = {}
    for page in range(lo - lo % 256 + align, hi - 256, 256):
        oid, span, flags = struct.unpack_from("<HHB", data, page)
        if flags == 0xFC and oid in heads:
            spans.setdefault(oid, {}).setdefault(span, data[page + 5 : page + 256])
    files = []
    for oid, (page, size, name) in sorted(heads.items()):
        parts = spans.get(oid, {})
        blob = b"".join(parts[s] for s in sorted(parts))[:size]
        files.append(
            {
                "name": name,
                "size": size,
                "container_offset": page,
                "data": blob,
                "complete": len(blob) == size,
            }
        )
    return files


# ---------------------------------------------------------------------- ESP32-C3


def in_ranges(addr: int, ranges) -> bool:
    return any(lo <= addr < hi for lo, hi in ranges)


def esp_image(data: bytes, off: int) -> dict | None:
    if data[off] != 0xE9 or data[off + 12 : off + 14] != b"\x05\x00":
        return None
    count, entry, hashed = (
        data[off + 1],
        struct.unpack_from("<I", data, off + 4)[0],
        data[off + 23],
    )
    if not 1 <= count <= 16 or not in_ranges(entry, ESP_CODE):
        return None
    pos, segments = off + 24, []
    for _ in range(count):
        addr, length = struct.unpack_from("<II", data, pos)
        if not in_ranges(addr, ESP_CODE + ESP_DATA) or pos + 8 + length > len(data):
            return None
        segments.append({"addr": addr, "offset": pos + 8, "length": length})
        pos += 8 + length
    size = ((pos - off) + 16) & ~15  # checksum byte closes a 16-byte block
    return {
        "offset": off,
        "size": size + (32 if hashed == 1 else 0),
        "entry": entry,
        "segments": segments,
    }


def esp_app_desc(data: bytes, image: dict) -> dict:
    first = image["segments"][0]["offset"]
    if struct.unpack_from("<I", data, first)[0] != 0xABCD5432:
        return {}
    keys = (
        ("version", 16, 32),
        ("project", 48, 32),
        ("time", 80, 16),
        ("date", 96, 16),
        ("idf", 112, 32),
    )
    return {k: cstr(data, first + o, n) for k, o, n in keys}


def esp_partitions(data: bytes) -> list[dict]:
    rows = []
    for match in re.finditer(rb"\xaa\x50[\x00-\x01][\x00-\xff]", data):
        o = match.start()
        name = data[o + 12 : o + 28].split(b"\0")[0]
        if name and all(32 <= b < 127 for b in name):
            kind, sub = data[o + 2], data[o + 3]
            addr, size = struct.unpack_from("<II", data, o + 4)
            rows.append(
                {
                    "container_offset": o,
                    "name": name.decode(),
                    "type": kind,
                    "subtype": sub,
                    "flash_offset": addr,
                    "size": size,
                }
            )
    return rows


# ------------------------------------------------------------------------ RP2350


def rp2350_images(data: bytes) -> list[dict]:
    """Pico SDK images: vector table, binary-info header 0x124 bytes in."""
    images = []
    for match in re.finditer(re.escape(struct.pack("<I", BI_MARKER)), data):
        start = match.start() - 0x124
        sp, reset = struct.unpack_from("<II", data, start)
        if not (0x20000000 <= sp <= 0x20082000 and reset & 1):
            continue
        base = reset & ~0xFFF
        bi_start, bi_end, mapping, end_marker = struct.unpack_from(
            "<4I", data, match.start() + 4
        )
        if end_marker != BI_END:
            continue

        def at(addr):
            return start + addr - base

        info = {}
        for ptr in range(bi_start, bi_end, 4):
            entry = struct.unpack_from("<I", data, at(ptr))[0]
            kind = struct.unpack_from("<H", data, at(entry))[0]
            key, value = struct.unpack_from("<II", data, at(entry) + 4)
            name = BI_NAMES.get(key, f"{key:#x}")
            info[name] = cstr(data, at(value)) if kind == 6 else value
        maps, ptr = [], mapping
        while True:
            src, dst, end = struct.unpack_from("<3I", data, at(ptr))
            if src == 0:
                break
            maps.append((src, dst, end))
            ptr += 12
        size = info.get("binary_end", base) - base
        images.append(
            {"offset": start, "base": base, "size": size, "info": info, "maps": maps}
        )
    return images


def thumb_text_end(data: bytes, image: dict) -> int:
    """End of code: the first 8 KiB of mostly-ASCII data (rodata) or the first load section."""
    limit = min(
        [s for s, d, e in image["maps"] if e > d] + [image["base"] + image["size"]]
    )
    off = image["offset"]

    def ascii_ratio(a):
        return sum(32 <= b < 127 for b in data[a : a + 1024]) / 1024

    for addr in range(image["base"], limit, 1024):
        if all(
            ascii_ratio(off + addr - image["base"] + k * 1024) > 0.6 for k in range(8)
        ):
            return addr
    return limit


def command_tables(data: bytes, image: dict, code_end: int, resolve) -> list[dict]:
    """Runs of at least 8 {name*, help*, handler*} rows: the USB console commands."""

    def row(off: int) -> dict | None:
        name, text, handler = struct.unpack_from("<3I", data, off)
        if not (handler & 1 and image["base"] <= handler < code_end):
            return None
        strings = [resolve(name), resolve(text)]
        strings = [printable(data, s, 1) if s is not None else None for s in strings]
        if None in strings:
            return None
        return {"name": strings[0], "help": strings[1], "handler": handler & ~1}

    return table_runs(data, image, 12, row)


def table_runs(data: bytes, image: dict, stride: int, row) -> list[dict]:
    """Concatenate every run of at least 8 consecutive rows that `row` accepts."""
    rows, off, end = [], image["offset"], image["offset"] + image["size"] - stride
    while off <= end:
        run = []
        while off + stride * len(run) <= end and (item := row(off + stride * len(run))):
            run.append(item)
        if len(run) >= 8:
            rows += run
            off += stride * len(run)
        else:
            off += 4
    return rows


def self_tests(data: bytes, image: dict, code_end: int, resolve) -> dict[str, list]:
    """Self-test tables {name*, data*, size, startup fn, shutdown fn[, 0]}.

    The console `self-test` writes each Z80 blob to xfs://ram/test.bin, which
    boot.zx loads at $8000; the 24-byte rows hold tokenised BASIC programs.
    """

    def row(off: int, stride: int) -> dict | None:
        name, blob, size, start, stop = struct.unpack_from("<5I", data, off)
        if stride == 24 and struct.unpack_from("<I", data, off + 20)[0]:
            return None
        if not (0 < size <= 0x10000) or any(
            f and not (f & 1 and image["base"] <= f < code_end) for f in (start, stop)
        ):
            return None
        where, text = resolve(blob), resolve(name)
        label = printable(data, text, 1) if text is not None else None
        if where is None or not label or "/" in label:
            return None
        return {"name": label, "offset": where, "size": size}

    return {
        kind: table_runs(data, image, stride, lambda off, s=stride: row(off, s))
        for kind, stride in (("z80", 20), ("basic", 24))
    }


def write_listing(path: Path, insns, header: str, string_at) -> int:
    """Two passes: label call targets, then print with string annotations."""
    insns = list(insns)
    targets = {
        t for _, _, t in ((a, m, c[1]) for a, m, _, _, c in insns) if t is not None
    }
    with path.open("w", encoding="utf-8", newline="\n") as out:
        out.write(header)
        for addr, mnemonic, op_str, raw, (value, call) in insns:
            if addr in targets:
                out.write(f"\nsub_{addr:08x}:\n")
            text = string_at(value) if value is not None else None
            note = f'  ; "{text}"' if text else ""
            if call is not None and f"{call:x}" not in op_str:  # RISC-V prints offsets
                note = f"  ; sub_{call:08x}"
            out.write(f"  {addr:08x}  {raw:<12} {mnemonic:<8} {op_str}{note}\n")
    return len(insns)


def thumb_insns(code: bytes, addr: int, read_word):
    import capstone

    md = capstone.Cs(
        capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS
    )
    md.skipdata = True
    literal = re.compile(r"\[pc, #(-?0x[0-9a-f]+|-?\d+)\]")
    for a, size, mnemonic, op_str in md.disasm_lite(code, addr):
        raw = code[a - addr : a - addr + size].hex()
        value = call = None
        m = literal.search(op_str)
        if m and mnemonic.startswith("ldr"):
            value = read_word(((a + 4) & ~3) + int(m.group(1), 0))
        elif mnemonic == "adr":
            value = ((a + 4) & ~3) + int(op_str.split("#")[-1], 0)
        elif mnemonic in ("bl", "blx") and op_str.startswith("#"):
            call = int(op_str[1:], 0)
        yield a, mnemonic, op_str, raw, (value, call)


def riscv_insns(code: bytes, addr: int):
    import capstone

    md = capstone.Cs(
        capstone.CS_ARCH_RISCV, capstone.CS_MODE_RISCV32 | capstone.CS_MODE_RISCVC
    )
    md.skipdata = True
    regs: dict[str, int] = {}
    for a, size, mnemonic, op_str in md.disasm_lite(code, addr):
        raw = code[a - addr : a - addr + size].hex()
        ops = [o.strip() for o in op_str.split(",")]
        value = call = None
        if mnemonic in ("lui", "c.lui"):
            regs[ops[0]] = (int(ops[1], 0) << 12) & 0xFFFFFFFF
        elif mnemonic in ("addi", "c.addi") and len(ops) >= 2:
            src = ops[1] if mnemonic == "addi" else ops[0]
            if src in regs:
                value = (regs[src] + int(ops[-1], 0)) & 0xFFFFFFFF
            regs.pop(ops[0], None)
        elif mnemonic in ("jal", "c.jal") and (mnemonic == "c.jal" or ops[0] == "ra"):
            call = a + int(ops[-1], 0)
            regs.clear()
        elif ops and ops[0] in regs:
            regs.pop(ops[0], None)
        yield a, mnemonic, op_str, raw, (value, call)


# ------------------------------------------------------------------------- build


def find_tool(name: str) -> str:
    found = shutil.which(name) or next(
        (str(p) for p in (Path("C:/z88dk/bin") / f"{name}.exe",) if p.exists()), None
    )
    if not found:
        raise SystemExit(f"{name} not found: install z88dk (docs/toolchain.md)")
    return found


def build(source: Path, out: Path | None) -> Path:
    data = source.read_bytes()
    header = parse_header(data)
    out = out or DEFAULT_DIR / header["version"]
    if out.exists() and any(out.iterdir()):
        if not (
            out / "manifest.json"
        ).exists():  # never wipe a directory we did not write
            raise SystemExit(f"{out} is not empty and holds no previous build")
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    dis = find_tool("z88dk-dis")
    manifest = {
        "source": source.name,
        "sha256": sha(data),
        "size": len(data),
        "header": header,
        "components": [],
        "z80_pages": [],
        "files": {},
    }

    def put(rel: str, blob: bytes) -> Path:
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
        manifest["files"][rel] = sha(blob)
        return path

    def component(
        name: str, off: int, size: int, address: int | None, rel: str | None = None
    ) -> None:
        blob = data[off : off + size]
        manifest["components"].append(
            {
                "name": name,
                "offset": off,
                "size": size,
                "address": address,
                "sha256": sha(blob),
            }
        )
        if rel:
            put(rel, blob)

    # Z80 Spectranet flash: 32 pages of 4 KiB.
    rom = data[Z80_OFF : Z80_OFF + Z80_PAGES * 0x1000]
    component(
        "Z80 Spectranet flash (32 pages)", Z80_OFF, len(rom), None, "z80/flash.bin"
    )
    for page in range(Z80_PAGES):
        blob = rom[page * 0x1000 : (page + 1) * 0x1000]
        info = z80_page_info(page, blob)
        manifest["z80_pages"].append(info)
        if info["kind"] in ("empty", "data"):
            if info["kind"] == "data":
                put(f"z80/page{page:02x}_data.bin", blob)
            continue
        slug = re.sub(r"[^a-z0-9]+", "_", info.get("name", "").lower()).strip("_")
        binary = put(f"z80/page{page:02x}{'_' + slug if slug else ''}.bin", blob)
        labels = {}
        if info["kind"] == "module":
            labels = {
                a: n
                for a, n in (
                    (info["reset"], "module_reset"),
                    (info["mount"], "module_mount"),
                    (0x2010, "module_call"),
                )
                if 0x2000 <= a < 0x3000
            }
        binary.with_suffix(".asm").write_text(
            f"; flash page ${page:02X} at ${info['org']:04X}\n"
            + z80_disassemble(binary, info["org"], labels, dis),
            encoding="utf-8",
            newline="\n",
        )
    manifest["jump_table"] = jump_table(rom)

    # Controller page $48 (served by the RP2350, paged into area B).
    gateway = controller_ops(data)
    if gateway:
        start, ops = gateway
        end = data.find(b"\0" * 32, start)
        component("Z80 controller page $48", start, end - start, 0x2000)
        binary = put("z80/controller_page48.bin", data[start:end])
        labels = {target: f"op_{op:02x}" for op, target in ops}
        binary.with_suffix(".asm").write_text(
            "; controller page $48 at $2000, reached through SPECTRANEXT ($3EF0)\n"
            + z80_disassemble(binary, 0x2000, labels, dis),
            encoding="utf-8",
            newline="\n",
        )
        manifest["controller_ops"] = [
            {"op": op, "handler": target} for op, target in ops
        ]

    # Embedded file table (/bin, /sys) and its Z80 programs.
    entries = romfs_entries(data)
    manifest["romfs"] = entries
    for row in entries:
        if row["type"] != 1:
            continue
        rel = f"romfs{row['dir'].rstrip('/')}/{row['name']}"
        blob = data[row["container_offset"] : row["container_offset"] + row["size"]]
        path = put(rel, blob)
        if row["dir"].startswith("/bin"):  # dot command: page $1E RST 0 calls $2000
            path.with_suffix(".asm").write_text(
                "; dot command at $2000, called with HL = argument text or 0\n"
                + z80_disassemble(path, 0x2000, {0x2000: "entry"}, dis),
                encoding="utf-8",
                newline="\n",
            )
        elif path.suffix.lower() == ".tap":
            for index, (head, body) in enumerate(tap_blocks(blob)):
                stem = (
                    path.parent
                    / f"{path.name}.d"
                    / f"{index:02d}_{re.sub(r'[^A-Za-z0-9]+', '_', head['name'] if head else 'headerless').strip('_')}"
                )
                stem.parent.mkdir(parents=True, exist_ok=True)
                binary = stem.with_suffix(".bin")
                binary.write_bytes(body)
                if head and head["type"] == 0:
                    stem.with_suffix(".bas").write_text(
                        detokenize(body[: head["param2"]]), encoding="utf-8"
                    )
                elif head and head["type"] == 3:
                    stem.with_suffix(".asm").write_text(
                        f"; {head['name']} CODE {head['param1']},{head['length']}\n"
                        + z80_disassemble(binary, head["param1"], {}, dis),
                        encoding="utf-8",
                        newline="\n",
                    )

    # RP2350 images (application and the embedded bootloader copy).
    def thumb_string(image: dict):
        def resolve(addr: int) -> int | None:
            for src, dst, end in image["maps"]:
                if dst <= addr < end:
                    addr = src + addr - dst
            off = image["offset"] + addr - image["base"]
            return (
                off
                if image["offset"] <= off < image["offset"] + image["size"]
                else None
            )

        def word(addr: int) -> int | None:
            off = resolve(addr)
            return struct.unpack_from("<I", data, off)[0] if off is not None else None

        def text(addr: int) -> str | None:
            off = resolve(addr)
            return printable(data, off) if off is not None else None

        return word, text, resolve

    manifest["rp2350"] = []
    for image in rp2350_images(data):
        name = image["info"].get("program_name", f"image_{image['base']:08x}")
        component(
            f"RP2350 {name}",
            image["offset"],
            image["size"],
            image["base"],
            f"rp2350/{name}.bin",
        )
        word, text, resolve = thumb_string(image)
        end = thumb_text_end(data, image)
        regions = [(image["base"], end, "text")] + [
            (d, e, f"ram_{d:08x}")
            for s, d, e in image["maps"]
            if e > d and 0x20000000 <= d < 0x20100000
        ]
        for lo, hi, tag in regions:
            src = (
                lo if tag == "text" else next(s for s, d, e in image["maps"] if d == lo)
            )
            off = image["offset"] + src - image["base"]
            count = write_listing(
                out / "rp2350" / f"{name}_{tag}.s",
                thumb_insns(data[off : off + hi - lo], lo, word),
                f"; {name} {tag} {lo:#010x}-{hi:#010x} (Thumb-2, linear sweep)\n",
                text,
            )
            manifest["files"][f"rp2350/{name}_{tag}.s"] = f"{count} instructions"
        manifest["rp2350"].append(
            {
                **{k: image[k] for k in ("offset", "base", "size", "maps")},
                "info": image["info"],
                "text_end": end,
                "commands": command_tables(data, image, end, resolve),
            }
        )
        tests = self_tests(data, image, end, resolve)
        for item in tests["z80"]:
            binary = put(
                f"rp2350/selftest/z80/{item['name']}.bin",
                data[item["offset"] : item["offset"] + item["size"]],
            )
            binary.with_suffix(".asm").write_text(
                f"; self-test {item['name']}: xfs://ram/test.bin loaded at $8000\n"
                + z80_disassemble(binary, 0x8000, {0x8000: "entry"}, dis),
                encoding="utf-8",
                newline="\n",
            )
        for item in tests["basic"]:  # each is a TAP: header plus BASIC program
            tap = data[item["offset"] : item["offset"] + item["size"]]
            path = put(f"rp2350/selftest/basic/{item['name']}.tap", tap)
            listing = [
                detokenize(body[: head["param2"]])
                for head, body in tap_blocks(tap)
                if head and head["type"] == 0
            ]
            path.with_suffix(".bas").write_text("".join(listing), encoding="utf-8")
        manifest["rp2350"][-1]["self_tests"] = tests

    # ESP32-C3 bootloader and application.
    manifest["esp32c3"] = []
    seen = 0
    for match in re.finditer(rb"\xe9[\x01-\x10]", data):
        if match.start() < seen or not (image := esp_image(data, match.start())):
            continue
        seen = image["offset"] + image["size"]
        desc = esp_app_desc(data, image)
        name = "app" if desc else "bootloader"
        component(
            f"ESP32-C3 {name}",
            image["offset"],
            image["size"],
            None,
            f"esp32c3/{name}.bin",
        )
        drom = [s for s in image["segments"] if in_ranges(s["addr"], ESP_DATA)]

        def text(addr: int, drom=drom) -> str | None:
            seg = next(
                (s for s in drom if s["addr"] <= addr < s["addr"] + s["length"]), None
            )
            return printable(data, seg["offset"] + addr - seg["addr"]) if seg else None

        for seg in image["segments"]:
            if in_ranges(seg["addr"], ESP_CODE):
                rel = f"esp32c3/{name}_{seg['addr']:08x}.s"
                code = data[seg["offset"] : seg["offset"] + seg["length"]]
                count = write_listing(
                    out / rel,
                    riscv_insns(code, seg["addr"]),
                    f"; ESP32-C3 {name} segment {seg['addr']:#010x} (RV32IMC, linear sweep)\n",
                    text,
                )
                manifest["files"][rel] = f"{count} instructions"
        manifest["esp32c3"].append({**image, "app_desc": desc})
    manifest["esp32c3_partitions"] = esp_partitions(data)

    for item in spiffs_files(data):
        blob = item.pop("data")
        put(f"esp32c3/web{item['name']}", blob)
        if item["name"].endswith(".gz") and item["complete"]:
            put(f"esp32c3/web{item['name'][:-3]}", gzip.decompress(blob))
        manifest.setdefault("esp32c3_web", []).append(item)

    strings = [
        f"{m.start():08x} {m.group().decode('ascii')}"
        for m in re.finditer(rb"[\x20-\x7e]{6,}", data)
    ]
    (out / "strings.txt").write_text(
        "\n".join(strings) + "\n", encoding="utf-8", newline="\n"
    )
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    (out / "README.md").write_text(
        index_markdown(manifest), encoding="utf-8", newline="\n"
    )
    return out


def index_markdown(m: dict) -> str:
    h = m["header"]
    lines = [
        f"# Spectranext firmware {h['version']}",
        "",
        f"Generated by `tools/firmware_ref.py` from `{m['source']}` (SHA-256 `{m['sha256']}`, {m['size']} bytes).",
        "Reference only; not canon. Format and evidence: `docs/firmware-image.md`.",
        "",
        f"Release note: {h['note'] or '-'}",
        f"Header timestamps: {', '.join(h['timestamps'])}",
        "",
        "## Components",
        "",
        "| Component | Container offset | Size | Address | SHA-256 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for c in m["components"]:
        addr = f"`{c['address']:#x}`" if c["address"] is not None else "-"
        lines.append(
            f"| {c['name']} | `{c['offset']:#x}` | {c['size']} | {addr} | `{c['sha256'][:16]}` |"
        )
    lines += [
        "",
        "## Z80 flash pages",
        "",
        "| Page | Kind | ID | Name | Org |",
        "| --- | --- | --- | --- | --- |",
    ]
    for p in m["z80_pages"]:
        if p["kind"] != "empty":
            ident = f"`{p['id']:02X}`" if "id" in p else "-"
            org = f"`${p['org']:04X}`" if "org" in p else "-"
            lines.append(
                f"| `{p['page']:02X}` | {p['kind']} | {ident} | {p.get('name', '')} | {org} |"
            )
    empty = [f"{p['page']:02X}" for p in m["z80_pages"] if p["kind"] == "empty"]
    lines += [
        "",
        f"Empty (erased) pages: {', '.join(empty) or 'none'}.",
        "",
        "## Jump table targets",
        "",
        "| Entry | Address | Target |",
        "| --- | --- | --- |",
    ]
    lines += [
        f"| {r['name']} | `${r['addr']:04X}` | "
        + (
            f"`{r['kind']} ${r['target']:04X}`"
            if r["target"] is not None
            else f"bytes `{r['bytes']}`"
        )
        + " |"
        for r in m["jump_table"]
    ]
    if m.get("controller_ops"):
        lines += [
            "",
            "## Controller gateway ops (`$3EF0`, page `$48`)",
            "",
            "| Op | Handler |",
            "| --- | --- |",
        ]
        lines += [
            f"| `{o['op']:02X}` ({o['op']}) | `${o['handler']:04X}` |"
            for o in m["controller_ops"]
        ]
    lines += ["", "## Embedded files", "", "| Path | Size |", "| --- | --- |"]
    lines += [
        f"| `{r['dir'].rstrip('/')}/{r['name']}` | {r['size']} |"
        for r in m["romfs"]
        if r["type"] == 1
    ]
    lines += [
        f"| ESP web `{w['name']}` | {w['size']} |" for w in m.get("esp32c3_web", [])
    ]
    for img in m["rp2350"]:
        lines += ["", f"## RP2350 `{img['info'].get('program_name', '?')}`", ""]
        lines += [
            f"- {k}: `{v:#x}`" if isinstance(v, int) else f"- {k}: {v}"
            for k, v in img["info"].items()
        ]
        lines.append(f"- Code listing ends at `{img['text_end']:#x}` (heuristic).")
        if img["commands"]:
            lines += ["", "| Console command | Handler | Help |", "| --- | --- | --- |"]
            lines += [
                "| `{}` | `{:#x}` | {} |".format(
                    c["name"], c["handler"], c["help"].replace("|", "\\|")
                )
                for c in img["commands"]
            ]
    for img in m["esp32c3"]:
        lines += ["", f"## ESP32-C3 image at `{img['offset']:#x}`", ""]
        lines += [f"- {k}: {v}" for k, v in img["app_desc"].items()]
        lines += [
            f"- segment `{s['addr']:#010x}` ({s['length']} bytes)"
            for s in img["segments"]
        ]
    if m["esp32c3_partitions"]:
        lines += [
            "",
            "## ESP32-C3 partition table",
            "",
            "| Name | Type | Subtype | Flash offset | Size |",
            "| --- | --- | --- | --- | --- |",
        ]
        lines += [
            f"| {p['name']} | {p['type']} | {p['subtype']} | `{p['flash_offset']:#x}` | `{p['size']:#x}` |"
            for p in m["esp32c3_partitions"]
        ]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------- fetch/diff


def fetch(channel: str, directory: Path) -> Path:
    def request(url):
        return urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    with urllib.request.urlopen(request(MANIFEST_URL[channel]), timeout=60) as response:
        manifest = json.load(response)
    url = manifest["file"]
    target = directory / url.rsplit("/", 1)[-1]
    if not target.exists():
        directory.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(request(url), timeout=600) as response:
            blob = response.read()
        parse_header(blob)  # refuse a truncated or corrupt download
        target.write_bytes(blob)
    print(f"{channel}: {url} (manifest timestamp {manifest.get('timestamp')})")
    return target


def diff(old: Path, new: Path) -> list[str]:
    a, b = (
        json.loads((p / "manifest.json").read_text(encoding="utf-8"))
        for p in (old, new)
    )
    lines = [f"{a['header']['version']} -> {b['header']['version']}"]
    for kind, key in (("component", "components"), ("Z80 page", "z80_pages")):
        label = (
            (lambda x: x["name"])
            if kind == "component"
            else (lambda x: f"${x['page']:02X} {x.get('name', x['kind'])}")
        )
        old_items = {label(x): x["sha256"] for x in a[key]}
        new_items = {label(x): x["sha256"] for x in b[key]}
        for name in sorted(old_items.keys() | new_items.keys()):
            if old_items.get(name) != new_items.get(name):
                state = (
                    "added"
                    if name not in old_items
                    else "removed"
                    if name not in new_items
                    else "changed"
                )
                lines.append(f"{kind} {state}: {name}")
    old_jt = {r["name"]: r["target"] for r in a["jump_table"]}

    def where(target: int | None) -> str:
        return f"${target:04X}" if target is not None else "-"

    lines += [
        f"jump table moved: {r['name']} {where(old_jt.get(r['name']))} -> {where(r['target'])}"
        for r in b["jump_table"]
        if old_jt.get(r["name"]) != r["target"]
    ]
    old_ops = {o["op"] for o in a.get("controller_ops", [])}
    lines += [
        f"controller op added: {o['op']:#04x}"
        for o in b.get("controller_ops", [])
        if o["op"] not in old_ops
    ]
    for rel in sorted(a["files"].keys() | b["files"].keys()):
        if not rel.endswith(".s") and a["files"].get(rel) != b["files"].get(rel):
            lines.append(
                f"file {'added' if rel not in a['files'] else 'removed' if rel not in b['files'] else 'changed'}: {rel}"
            )
    return lines


# ------------------------------------------------------------------------- check

DEFAULT_BASELINE = ROOT / "tools" / "firmware_facts.json"
COPY_OPS = (2, 3, 5, 6, 7, 8)
# `ld bc,nn`, optionally `ld de,nn` or `ld hl,nn`, then `ldir`.
COPY = re.compile(rb"\x01(..)(?:[\x11\x21]..)?\xed\xb0", re.S)
SUBMIT = (
    re.compile(
        rb"\xf5\x3e\xff\x32\xff\x2f\xf1\x32\xfe\x2f\x3a\xff\x2f\xfe\xff\x28\xf9\xb7\xc9"
    ),
    "push af / ld a,$FF / ld ($2FFF),a / pop af / ld ($2FFE),a / "
    "ld a,($2FFF) / cp $FF / jr z,-7 / or a / ret",
)
# Code at the jump-table targets in page 0; call targets and scratch addresses move.
SHAPES = {
    "SPECTRANEXT": (
        re.compile(rb"\x08\x3e\x48\xcd..\x08\xcd\x00\x20\x08\xcd..\x08\xc9", re.S),
        "ex af,af' / ld a,$48 / call nn / ex af,af' / call $2000 / "
        "ex af,af' / call nn / ex af,af' / ret",
    ),
    "HLCALL": (
        re.compile(rb"\x22(..)\x21\x7c\x00\xe5\x2a\1\xe9", re.S),
        "ld (nn),hl / ld hl,$007C / push hl / ld hl,(nn) / jp (hl)",
    ),
    "IXCALL": (
        re.compile(rb"\x22(..)\x21\x7c\x00\xe5\x2a\1\xdd\xe9", re.S),
        "ld (nn),hl / ld hl,$007C / push hl / ld hl,(nn) / jp (ix)",
    ),
    "SETPAGEA": (
        re.compile(rb"\xc5\x01\x3b\x00\x32\x06\x3f\xed\x79\xc1\xc9"),
        "push bc / ld bc,$003B / ld ($3F06),a / out (c),a / pop bc / ret",
    ),
}
# Page $0F copies through page $48 mapped at $1000: request in, reply out.
MATCHMAKING = {
    "request": re.compile(rb"\x11\x00\x18\x01(..)\xed\xb0", re.S),
    "reply": re.compile(rb"\x21\x00\x18\x11..\x01(..)\xed\xb0", re.S),
}


def xfs_path_mount_facts(rom: bytes) -> dict:
    """Classify the slot write in the four XFS path handlers we prime."""
    xfs = next(
        (
            p
            for off in range(0, len(rom), 0x1000)
            if (p := rom[off : off + 0x1000]).startswith(b"\xaa\x3d")
        ),
        b"",
    )
    facts = {}
    for name, vector in (
        ("unlink", 0x1C),
        ("mkdir", 0x1F),
        ("rmdir", 0x22),
        ("rename", 0x4C),
    ):
        stores_slot = None
        if xfs[vector : vector + 1] == b"\xc3" and len(xfs) >= vector + 3:
            offset = int.from_bytes(xfs[vector + 1 : vector + 3], "little") - 0x2000
            # push hl/de/bc, [save A], map XFS, [restore A and store slot],
            # then point DE (BC for RENAME) at the path workspace.
            dest = b"\x01" if name == "rename" else b"\x11"
            body = xfs[offset : offset + 16] if offset >= 0 else b""
            if re.match(
                rb"\xe5\xd5\xc5\xf5\xcd..\xf1\x32\x06\x10" + dest + rb"\x08\x10",
                body,
                re.S,
            ):
                stores_slot = True
            elif re.match(rb"\xe5\xd5\xc5\xcd.." + dest + rb"\x08\x10", body, re.S):
                stores_slot = False
        facts[f"xfs.{name}.stores_mount"] = stores_slot
    return facts


def dispatch_cap(listing: str) -> int | None:
    """`cmp rN,#cap / bhi / tbb|tbh [pc, rN` just after the "snx: dequeue cmd=" log."""
    at = listing.find('"snx: dequeue cmd=')
    lines = listing[at : at + 4096].splitlines()[:64] if at >= 0 else []
    for a, b, c in zip(lines, lines[1:], lines[2:]):
        m = re.search(r"\bcmp\s+(r\d+), #(\w+)$", a)
        if m and " bhi" in b and re.search(rf"\btb[bh]\s+\[pc, {m[1]}\b", c):
            return int(m[2], 0)
    return None


def firmware_facts(build_dir: Path) -> dict:
    """Driver-visible facts of a `build` output: hashes and shapes, no vendor bytes."""
    app = (build_dir / "rp2350" / "spectranext.bin").read_bytes()
    data = bytes(APP_OFF) + app  # controller_ops() searches from the RP2350 offset
    gateway = controller_ops(data)
    if not gateway:
        raise SystemExit(f"{build_dir}: controller page $48 dispatch chain not found")
    start, ops = gateway
    page = data[start : data.find(b"\0" * 32, start)]
    tail = page.rfind(b"\0") + 1  # the version string closes the page ($2373 in 1.4)
    if b"\x21" + struct.pack("<H", 0x2000 + tail) in page:  # op $0F: ld hl,version
        page = page[:tail]
    entries = sorted({target for _, target in ops}) + [0x2000 + len(page)]
    facts: dict = {"controller.ops": sorted(op for op, _ in ops)}
    for op, target in sorted(ops):
        body = page[target - 0x2000 : entries[entries.index(target) + 1] - 0x2000]
        facts[f"controller.op{op:02x}.sha256"] = sha(body)
        if op in COPY_OPS:
            facts[f"controller.op{op:02x}.copy_sizes"] = [
                struct.unpack("<H", m[1])[0] for m in COPY.finditer(body)
            ]
    pattern, shape = SUBMIT
    facts["controller.submit"] = shape if len(pattern.findall(page)) == 1 else None

    rom = (build_dir / "z80" / "flash.bin").read_bytes()
    facts.update(xfs_path_mount_facts(rom))
    for row in jump_table(rom):
        if row["name"] in SHAPES:
            pattern, shape = SHAPES[row["name"]]
            ok = row["kind"] == "jp" and row["target"] < 0x1000  # page 0 at $0000
            ok = ok and pattern.match(rom, row["target"])
            facts[f"jump.{row['name']}"] = shape if ok else None
    for key, pattern in MATCHMAKING.items():
        found = pattern.findall(rom[0xF000:0x10000])
        size = struct.unpack("<H", found[0])[0] if len(found) == 1 else None
        facts[f"matchmaking.{key}_size"] = size

    listing = build_dir / "rp2350" / "spectranext_text.s"
    facts["rp2350.dispatch_cap"] = dispatch_cap(listing.read_text(encoding="utf-8"))
    return facts


def compare_facts(old: dict, new: dict) -> list[str]:
    lines = []
    for key in sorted(old.keys() | new.keys()):
        if key not in new:
            lines.append(f"removed: {key} (was {json.dumps(old[key])})")
        elif key not in old:
            lines.append(f"added: {key} = {json.dumps(new[key])}")
        elif old[key] != new[key]:
            lines.append(
                f"changed: {key} {json.dumps(old[key])} -> {json.dumps(new[key])}"
            )
    return lines


def check(build_dir: Path, baseline: Path, accept: bool) -> int:
    manifest = json.loads((build_dir / "manifest.json").read_text(encoding="utf-8"))
    version, facts = manifest["header"]["version"], firmware_facts(build_dir)
    missing = [key for key, value in facts.items() if value is None]
    if missing:
        print(f"not extracted (null): {', '.join(missing)}")
    if accept:
        baseline.write_text(
            json.dumps({"firmware": version, "facts": facts}, indent=1) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(f"{baseline}: accepted {version}")
        return 0
    if not baseline.exists():
        print(f"{baseline} missing: review a build, then run check --accept")
        return 1
    old = json.loads(baseline.read_text(encoding="utf-8"))
    lines = compare_facts(old["facts"], facts)
    print(f"{old['firmware']} -> {version}: {len(lines)} driver facts changed")
    for line in lines:
        print(line)
    return 1 if lines else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("fetch")
    p.add_argument("channel", choices=sorted(MANIFEST_URL))
    p.add_argument("--dir", type=Path, default=DEFAULT_DIR / "downloads")
    p = sub.add_parser("build")
    p.add_argument("image", type=Path)
    p.add_argument("--out", type=Path)
    p = sub.add_parser("diff")
    p.add_argument("old", type=Path)
    p.add_argument("new", type=Path)
    p = sub.add_parser("check")
    p.add_argument("build_dir", type=Path)
    p.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    p.add_argument("--accept", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "fetch":
        print(fetch(args.channel, args.dir))
    elif args.command == "build":
        print(build(args.image, args.out))
    elif args.command == "check":
        return check(args.build_dir, args.baseline, args.accept)
    else:
        print("\n".join(diff(args.old, args.new)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
