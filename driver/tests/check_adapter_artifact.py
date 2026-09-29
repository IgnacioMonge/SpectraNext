#!/usr/bin/env python3
"""Bind the compatibility adapter's fragile handle/LSEEK invariants.

The host VFS suite covers the native C API.  This checker reads the linked
Z80 artifact so an adapter regression cannot hide behind successful assembly.
"""

import argparse
from pathlib import Path
import re


def symbol(text, name):
    match = re.search(
        r"^%s\s*=\s*\$([0-9A-Fa-f]+)" % re.escape(name), text, re.M
    )
    if not match:
        raise SystemExit("[ERR] adapter symbol %s missing" % name)
    return int(match.group(1), 16)


def call_bytes(address):
    return bytes((0xCD, address & 0xFF, address >> 8))


def jump_bytes(address):
    return bytes((0xC3, address & 0xFF, address >> 8))


def store_a_bytes(address):
    return bytes((0x32, address & 0xFF, address >> 8))


def store_hl_bytes(address):
    return bytes((0x22, address & 0xFF, address >> 8))


def require(condition, message):
    if not condition:
        raise SystemExit("[ERR] " + message)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--map", required=True)
    parser.add_argument("--bin", required=True)
    parser.add_argument("--state-base", required=True, type=lambda v: int(v, 0))
    parser.add_argument("--dir-scratch", required=True, type=lambda v: int(v, 0))
    args = parser.parse_args()

    map_text = Path(args.map).read_text(encoding="utf-8", errors="replace")
    image = Path(args.bin).read_bytes()
    code_head = symbol(map_text, "__code_user_head")

    def code_slice(first, after):
        start = symbol(map_text, first) - code_head
        end = symbol(map_text, after) - code_head
        require(0 <= start < end <= len(image), "%s artifact range invalid" % first)
        return image[start:end]

    require(symbol(map_text, "_esx_handle") == args.state_base,
            "compatibility state does not match the explicit fixture binding")
    require(symbol(map_text, "_spxn_xfs_state_end") == args.state_base + 20,
            "compatibility state has an unexpected size")
    require(symbol(map_text, "_spxn_xfs_init") == symbol(map_text, "xfs_clear_state"),
            "XFS initializer must use the common state clear")
    require(symbol(map_text, "_spxn_xfs_dir_scratch") == args.dir_scratch,
            "directory scratch does not match the explicit fixture binding")

    ixcall = call_bytes(symbol(map_text, "_spxn_rom_ixcall"))
    regs = symbol(map_text, "_spxn_regs")
    open_call = call_bytes(symbol(map_text, "xfs_open"))
    close_call = call_bytes(symbol(map_text, "_esx_fclose"))
    publish_jump = jump_bytes(symbol(map_text, "xfs_publish_handle"))

    seek = code_slice("_spxn_xfs_fseek", "_esx_opendir")
    require(seek.count(ixcall) == 1,
            "fseek must issue exactly one ROM LSEEK")
    require(open_call not in seek and close_call not in seek,
            "fseek must not emulate seek through close/reopen")
    require(b"\xFE\x01" in seek,
            "fseek must require a live file handle")
    require(store_hl_bytes(regs + 5) in seek,
            "fseek must pass the low offset word in HL")
    require(store_a_bytes(regs) in seek,
            "fseek must pass the active fd in A")
    zero_args = (b"\xAF" + store_a_bytes(regs + 1) +
                 store_a_bytes(regs + 2) + store_a_bytes(regs + 3) +
                 store_a_bytes(regs + 4))
    require(zero_args in seek,
            "fseek must pass SEEK_SET in C and a zero high offset word in DE")
    require(b"\x21\xCF\x3E" + ixcall in seek,
            "fseek must dispatch ROM LSEEK at 0x3ECF through IXCALL")

    opening = code_slice("xfs_open", "_esx_fread")
    require(opening.count(close_call) == 1 and opening.count(ixcall) == 1,
            "open must use the common close once, then issue one ROM OPEN")
    require(opening.count(publish_jump) == 1,
            "open must publish its ROM fd through the checked encoder")

    update = code_slice("_esx_fopen_update", "_esx_freplace")
    require(
        update == b"\x3E\x02\x11\x02\x00\x01\x00\x00"
        + jump_bytes(symbol(map_text, "xfs_open")),
        "esx_fopen_update must write-open with DE=$0002, BC=0 via xfs_open",
    )

    seek_end = code_slice("_esx_fseek_end", "xfs_select_slot0")
    require(seek_end.count(ixcall) == 1 and close_call not in seek_end,
            "fseek_end must issue one ROM LSEEK and never close the handle")
    require(b"\xFE\x01" in seek_end,
            "fseek_end must require a live file handle")
    require(
        store_a_bytes(regs)
        + b"\x3E\x02"
        + store_a_bytes(regs + 1)
        + b"\xAF"
        + store_a_bytes(regs + 2)
        + store_a_bytes(regs + 3)
        + store_a_bytes(regs + 4)
        + store_a_bytes(regs + 5)
        + store_a_bytes(regs + 6)
        in seek_end,
        "fseek_end must pass fd in A, SEEK_END in C and a zero DEHL offset",
    )
    require(b"\x21\xCF\x3E" + ixcall in seek_end,
            "fseek_end must dispatch ROM LSEEK at 0x3ECF through IXCALL")

    reading = code_slice("_esx_fread", "xfs_io_fail")
    require(reading.count(b"\xFE\x01") >= 2,
            "read must require a live read-only file handle")
    writing = code_slice("_esx_fwrite", "_esx_fclose")
    require(b"\xFE\x01" in writing and b"\xFE\x02" in writing,
            "write must require a live write-mode file handle")

    rename = code_slice("_esx_frename", "_esx_mkdir")
    require(rename.count(close_call) == 1 and rename.count(ixcall) == 1,
            "rename must close one predecessor and issue one ROM RENAME")
    require(store_hl_bytes(regs + 5) in rename and
            store_hl_bytes(regs + 3) in rename,
            "rename must pass old and new path pointers")
    require(b"\x21\xE4\x3E" + ixcall in rename,
            "rename must dispatch ROM RENAME at 0x3EE4 through IXCALL")

    opendir = code_slice("_esx_opendir", "_esx_readdir")
    require(opendir.count(close_call) == 1 and opendir.count(ixcall) == 1,
            "opendir must use the common close once, then issue one ROM OPENDIR")
    require(opendir.count(publish_jump) == 1,
            "opendir must publish its ROM fd through the checked encoder")

    select_slot = code_slice("xfs_select_slot0", "xfs_clear_state")
    require(select_slot.startswith(b"\xE5\xC5\xD5"),
            "slot selection must preserve HL, BC and DE")
    require(select_slot.endswith(b"\xD1\xC1\xE1\xC9"),
            "slot selection must restore DE, BC and the path pointer in HL")

    publish = code_slice("xfs_publish_handle", "xfs_adapter_end")
    require(len(publish) >= 5 and publish[3:5] == b"\x3C\x20",
            "checked encoder must detect fd+1 wrapping from 0xff to zero")
    require(publish.count(close_call) == 1,
            "fd 0xff must be closed when fd+1 wraps to failure handle zero")

    print("adapter artifact invariants hold")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
