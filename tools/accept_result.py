"""Validation for the one-shot ROM ACCEPT diagnostic trace."""

from __future__ import annotations


TRACE_SIZE = 16
MAGIC = b"ACPT"

STAGE_WAITING = 0x04
STAGE_RETURNED = 0x07
INVALID_BASE = 0xE0

FLAG_ENTERED = 0x01
FLAG_RETURNED = 0x02
FLAG_CARRY = 0x04

SN_IR_CON = 0x01
SN_SR_LISTEN = 0x14
SN_SR_ESTABLISHED = 0x17

STATUS_SUCCESS = "success"
STATUS_RETURNED = "returned"
STATUS_PREPARED = "prepared"
STATUS_INVALID = "invalid"


def classify_accept_result(raw: bytes) -> tuple[str, str]:
    if len(raw) != TRACE_SIZE:
        return STATUS_INVALID, f"invalid trace length {len(raw)} (expected {TRACE_SIZE})"
    if raw[:4] != MAGIC:
        return STATUS_INVALID, "invalid trace magic"

    stage = raw[4]
    listener_fd = raw[5]
    bank_page = raw[6]
    map_value = raw[7]
    pre_ir, pre_sr = raw[8], raw[9]
    live_ir, live_sr = raw[10], raw[11]
    flags = raw[12]
    accept_a = raw[13]
    invalid = raw[14]
    stage_copy = raw[15]

    if stage != stage_copy:
        return STATUS_INVALID, f"torn trace stage {stage:02X}/{stage_copy:02X}"
    if stage >= INVALID_BASE or invalid:
        reason = invalid or stage
        return STATUS_INVALID, f"diagnostic stopped before ACCEPT (stage {reason:02X})"
    if not 0x14 <= bank_page <= 0x17:
        return STATUS_INVALID, f"invalid listener bank page {bank_page:02X}"
    if pre_sr != SN_SR_LISTEN:
        return STATUS_INVALID, f"invalid PRE state IR={pre_ir:02X} SR={pre_sr:02X}"

    identity = (
        f"listener fd {listener_fd:02X}, bank {bank_page:02X}, "
        f"map {map_value:02X}, PRE IR={pre_ir:02X} SR={pre_sr:02X}"
    )
    if stage == STAGE_WAITING:
        if flags != 0:
            return STATUS_INVALID, f"PRE trace has unexpected flags {flags:02X}"
        return STATUS_PREPARED, identity

    if stage != STAGE_RETURNED:
        return STATUS_INVALID, f"incomplete persisted stage {stage:02X}"
    if flags & (FLAG_ENTERED | FLAG_RETURNED) != (FLAG_ENTERED | FLAG_RETURNED):
        return STATUS_INVALID, f"RETURN trace has incomplete flags {flags:02X}"
    if live_sr != SN_SR_ESTABLISHED or not live_ir & SN_IR_CON:
        return STATUS_INVALID, f"invalid LIVE state IR={live_ir:02X} SR={live_sr:02X}"

    if flags & FLAG_CARRY:
        return STATUS_RETURNED, (
            f"ACCEPT returned carry with A={accept_a:02X}; {identity}; "
            f"LIVE IR={live_ir:02X} SR={live_sr:02X}"
        )
    if accept_a == listener_fd:
        return STATUS_RETURNED, (
            f"ACCEPT returned the listener fd {accept_a:02X}; {identity}"
        )
    return STATUS_SUCCESS, (
        f"ACCEPT returned fd {accept_a:02X}; {identity}; "
        f"LIVE IR={live_ir:02X} SR={live_sr:02X}"
    )
