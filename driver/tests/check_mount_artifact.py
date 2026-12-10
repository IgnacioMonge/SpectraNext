#!/usr/bin/env python3
"""Bind the shared ROM and special MOUNT ABI in a linked Z80 artifact."""

import argparse
from pathlib import Path
import re


def symbol(text, name):
    match = re.search(r"^%s\s*=\s*\$([0-9A-Fa-f]+)" % re.escape(name), text, re.M)
    if not match:
        raise SystemExit("[ERR] mount symbol %s missing" % name)
    return int(match.group(1), 16)


def require(condition, message):
    if not condition:
        raise SystemExit("[ERR] " + message)


def call(address):
    return bytes((0xCD, address & 0xFF, address >> 8))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--map", required=True)
    parser.add_argument("--bin", required=True)
    args = parser.parse_args()

    map_text = Path(args.map).read_text(encoding="utf-8", errors="replace")
    image = Path(args.bin).read_bytes()
    image_head = symbol(map_text, "__CODE_head")

    push_di = symbol(map_text, "asm_z80_push_di")
    pop_ei = symbol(map_text, "asm_z80_pop_ei")
    require(
        symbol(map_text, "__Z80_NMOS") == 1,
        "target must bind the NMOS Z80 interrupt path",
    )

    bridge_start = symbol(map_text, "_spxn_rom_hlcall") - image_head
    bridge_end = symbol(map_text, "_spxn_rom_error") - image_head
    require(
        0 <= bridge_start < bridge_end <= len(image), "shared ROM bridge range invalid"
    )
    bridge = image[bridge_start:bridge_end]
    require(
        bridge.count(call(push_di)) == 2,
        "HLCALL/IXCALL must capture IFF with the NMOS-safe helper",
    )
    require(
        bridge.count(call(pop_ei)) == 1,
        "HLCALL/IXCALL must restore IFF with the NMOS-safe helper",
    )
    for entry in ("_spxn_rom_hlcall", "_spxn_rom_ixcall"):
        offset = symbol(map_text, entry) - image_head
        require(image[offset:offset + 7] == call(push_di) + b"\xfd\xe5\xdd\xe5",
                entry + " must save IX/IY above the IFF word")
    require(
        b"\xdd\xe1\xfd\xe1" + call(pop_ei) in bridge,
        "shared ROM bridge must restore IX/IY before enabling interrupts",
    )
    require(
        b"\xed\x57" not in bridge, "shared ROM bridge must not capture IFF with LD A,I"
    )

    probe_start = symbol(map_text, "spxn_ctrlreg_probe_locked") - image_head
    probe_end = symbol(map_text, "_spxn_rom_detect") - image_head
    require(0 <= probe_start < probe_end <= len(image), "CTRLREG probe range invalid")
    probe = image[probe_start:probe_end]
    require(
        bytes.fromhex("ed 78 e6 f8 57") in probe,
        "CTRLREG fallback must save only control bits 3-7",
    )
    require(
        probe.count(b"\xe6\x08") == 1,
        "Spectranext CTRLREG probe must retain bit 3 only while probing",
    )
    require(
        b"\x3e\x80\xed\x79" in probe,
        "Spectranext CTRLREG final write must be the bare bit-7 state",
    )
    require(
        b"\x7a\xe6\x08\xf6\x80\xed\x79" not in probe,
        "Spectranext CTRLREG final write must clear bit 3, the trap "
        "enable: an armed trap raises NMI inside cart flash while "
        "HLCALL has the cart paged over $0000-$3FFF",
    )
    require(
        b"\xb7\xc8" in probe,
        "Spectranext CTRLREG match must return without restoring readback",
    )

    start = symbol(map_text, "_spxmount_rom_mount") - image_head
    end = symbol(map_text, "__code_user_tail") - image_head
    require(0 <= start < end <= len(image), "mount bridge range invalid")
    bridge = image[start:end]

    regs = symbol(map_text, "_spxn_regs")
    last_error = symbol(map_text, "_spxn_rom_last_error")
    sequence = (
        call(push_di)
        + b"\xfd\xe5\xdd\xe5"  # save indices above IFF for early restoration
        + b"\xe5\xdd\xe1"  # caller HL -> IX descriptor
        + bytes((0x3A, regs & 0xFF, regs >> 8))
        + call(0x3FF9)  # PAGEIN
        + call(0x3EA8)  # raw MOUNT, IX preserved
        + b"\xf5"
        + call(0x007C)
        + b"\xf1"  # preserve flags, PAGEOUT
        + b"\xf5\xc1"  # ROM AF -> BC while pop_ei consumes saved IFF
        + b"\xdd\xe1\xfd\xe1"  # restore IX/IY before interrupts can run
        + call(pop_ei)
        + b"\xc5\xf1"
    )
    require(
        bridge.startswith(sequence),
        "MOUNT must preserve IX/IY/IFF, page in, call raw MOUNT and page out",
    )
    require(
        bytes((0x32, last_error & 0xFF, last_error >> 8)) in bridge,
        "MOUNT carry must update the shared ROM diagnostic byte",
    )
    require(bridge.endswith(b"\xc9"), "MOUNT bridge must return")

    print("ROM/mount artifact invariants hold")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
