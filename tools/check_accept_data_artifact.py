"""Static gates for production and proof ACCEPT data paths."""

from __future__ import annotations

import argparse
from pathlib import Path

from check_accept_artifact import ORG, symbols


ROM_ACCEPT = bytes((0x21, 0x09, 0x3E))


def accept_body_errors(map_text: str, code: bytes, label: str) -> list[str]:
    syms = symbols(map_text)
    errors: list[str] = []
    for name in ("_spxn_accept", "_spxn_rom_hlcall"):
        if name not in syms:
            errors.append(f"{label}: missing symbol {name}")
    if errors:
        return errors
    start = syms["_spxn_accept"] - ORG
    end = min(start + 96, len(code))
    if start < 0 or start >= len(code):
        return [f"{label}: spxn_accept lies outside CODE binary"]
    body = code[start:end]
    if ROM_ACCEPT not in body:
        errors.append(f"{label}: spxn_accept does not load ROM_ACCEPT ($3E09)")
    target = syms["_spxn_rom_hlcall"]
    call_hlcall = bytes((0xCD, target & 0xFF, target >> 8))
    if call_hlcall not in body:
        errors.append(f"{label}: spxn_accept does not call spxn_rom_hlcall")
    return errors


def validate_accept_data_artifact(
    data_map: str, data_code: bytes, normal_map: str, normal_code: bytes
) -> list[str]:
    errors: list[str] = []
    syms = symbols(data_map)
    required = (
        "_spxn_accept",
        "_spxn_rom_hlcall",
        "_spxn_proof_listen_fd",
        "_spxn_proof_conn_fd",
        "_main",
        "_trace",
    )
    for name in required:
        if name not in syms:
            errors.append(f"missing symbol {name}")
    if errors:
        return errors

    for name in ("_spxn_proof_listen_fd", "_spxn_proof_conn_fd"):
        if name in normal_map:
            errors.append(f"proof-only accessor {name} leaked into normal TAP")

    errors.extend(accept_body_errors(data_map, data_code, "data proof"))
    errors.extend(accept_body_errors(normal_map, normal_code, "normal TAP"))
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-map", type=Path, required=True)
    ap.add_argument("--data-code", type=Path, required=True)
    ap.add_argument("--normal-map", type=Path, required=True)
    ap.add_argument("--normal-code", type=Path, required=True)
    args = ap.parse_args()
    errors = validate_accept_data_artifact(
        args.data_map.read_text(encoding="utf-8", errors="replace"),
        args.data_code.read_bytes(),
        args.normal_map.read_text(encoding="utf-8", errors="replace"),
        args.normal_code.read_bytes(),
    )
    if errors:
        for error in errors:
            print(f"FAIL {error}")
        return 1
    print("accept data artifact gates hold")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
