"""Static gates for the deliberately unsafe ACCEPT proof artifact."""

from __future__ import annotations

import argparse
import re
from pathlib import Path


ORG = 0x8000
CALL_HLCALL = bytes((0xCD, 0xFA, 0x3F))
CALL_POPPAGEA = bytes((0xCD, 0x84, 0x3E))
CALL_PAGEOUT = bytes((0xCD, 0x7C, 0x00))
BORDER_YELLOW = bytes((0x3E, 0x06, 0xD3, 0xFE))


def symbols(text: str) -> dict[str, int]:
    found: dict[str, int] = {}
    pattern = re.compile(r"^([A-Za-z0-9_.$]+)\s+= \$([0-9A-Fa-f]+)\b", re.MULTILINE)
    for name, value in pattern.findall(text):
        found[name] = int(value, 16)
    return found


def validate_accept_artifact(
    accept_map: str, code: bytes, normal_map: str
) -> list[str]:
    errors: list[str] = []
    syms = symbols(accept_map)
    required = (
        "_spxn_accept_probe",
        "_spxn_accept_live_observed",
        "_spxn_accept_call_site",
        "_spxn_accept_returned",
        "_spxn_proof_listen_fd",
        "_spxn_accept",
        "_trace",
    )
    for name in required:
        if name not in syms:
            errors.append(f"missing symbol {name}")
    if errors:
        return errors

    if "FD_MAP" in accept_map:
        errors.append("unvalidated FD_MAP is linked into the ACCEPT proof")
    if "_spxn_proof_listen_fd" in normal_map:
        errors.append("proof-only listener accessor leaked into the normal TAP")
    if syms["_trace"] < 0x4000:
        errors.append("trace is inside the pageable cartridge window")

    live = syms["_spxn_accept_live_observed"]
    call = syms["_spxn_accept_call_site"]
    returned = syms["_spxn_accept_returned"]
    if not live < call < returned:
        errors.append("critical proof labels are not ordered LIVE < CALL < RETURN")
        return errors

    start = live - ORG
    call_offset = call - ORG
    end = call_offset + len(CALL_HLCALL)
    if start < 0 or end > len(code):
        errors.append("critical proof range lies outside CODE binary")
        return errors

    critical = code[start:end]
    if code[call_offset:end] != CALL_HLCALL:
        errors.append("call-site is not CALL HLCALL ($3FFA)")
    if critical.count(CALL_HLCALL) != 1:
        errors.append("critical range must contain exactly one HLCALL")
    if CALL_POPPAGEA not in critical or CALL_PAGEOUT not in critical:
        errors.append("critical range does not restore cart paging before ACCEPT")
    iff_restore = any(
        critical[index] == 0xF1
        and critical[index + 1] == 0xE2
        and critical[index + 4] == 0xFB
        for index in range(max(0, len(critical) - 4))
    )
    if not iff_restore:
        errors.append("critical range does not restore caller IFF2")
    if critical.count(BORDER_YELLOW) != 1:
        errors.append("critical range must contain one yellow entry marker")

    # Immediate call tail: LD A,(saved fd); LD HL,$3E09; CALL $3FFA.
    tail_start = call_offset - 6
    tail = code[tail_start:end]
    if len(tail) != 9 or tail[0] != 0x3A or tail[3:6] != bytes((0x21, 0x09, 0x3E)):
        errors.append("ACCEPT call tail does not load saved fd and ROM_ACCEPT")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--accept-map", type=Path, required=True)
    ap.add_argument("--accept-code", type=Path, required=True)
    ap.add_argument("--normal-map", type=Path, required=True)
    args = ap.parse_args()

    errors = validate_accept_artifact(
        args.accept_map.read_text(encoding="utf-8", errors="replace"),
        args.accept_code.read_bytes(),
        args.normal_map.read_text(encoding="utf-8", errors="replace"),
    )
    if errors:
        for error in errors:
            print(f"FAIL {error}")
        return 1
    print("accept artifact gates hold")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
