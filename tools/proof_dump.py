"""Validation for the proof TAP's two W5100 register snapshots."""

from __future__ import annotations


SN_IR_CON = 0x01
SN_SR_LISTEN = 0x14
SN_SR_SYN_RECV = 0x16
SN_SR_ESTABLISHED = 0x17
SN_SR_CLOSE_WAIT = 0x1C
SN_SR_OFFSET = 3
SN_IR_OFFSET = 2
SNAPSHOT_SIZE = 21
DUMP_SIZE = SNAPSHOT_SIZE * 2


def _register(raw: bytes, snapshot: int, bank: int, offset: int) -> int:
    return raw[snapshot * SNAPSHOT_SIZE + bank * 4 + offset]


def _fd_map(raw: bytes, snapshot: int) -> bytes:
    base = snapshot * SNAPSHOT_SIZE + 16
    return raw[base : base + 5]


def classify_dump(raw: bytes) -> tuple[bool, str]:
    """Return whether PRE/LIVE proves the expected inbound TCP transition."""
    if len(raw) != DUMP_SIZE:
        return False, f"invalid dump length {len(raw)} (expected {DUMP_SIZE})"

    listeners = [
        bank
        for bank in range(4)
        if _register(raw, 0, bank, SN_SR_OFFSET) == SN_SR_LISTEN
    ]
    if len(listeners) != 1:
        return False, f"PRE contains {len(listeners)} LISTEN banks (expected 1)"

    bank = listeners[0]
    page = 0x14 + bank
    if page not in _fd_map(raw, 0) or page not in _fd_map(raw, 1):
        return False, f"listener S{bank} page {page:02X} is absent from the fd map"

    live_ir = _register(raw, 1, bank, SN_IR_OFFSET)
    live_sr = _register(raw, 1, bank, SN_SR_OFFSET)
    if live_sr == SN_SR_ESTABLISHED:
        if not live_ir & SN_IR_CON:
            return False, f"listener S{bank} reached SR=17 without IR.CON"
        return True, f"listener S{bank} transitioned SR=14->17 with IR.CON"

    if live_sr == SN_SR_LISTEN:
        established = [
            other
            for other in range(4)
            if other != bank
            and _register(raw, 1, other, SN_SR_OFFSET) == SN_SR_ESTABLISHED
        ]
        if established:
            return False, (
                f"listener S{bank} stayed SR=14 while S{established[0]} reached SR=17"
            )
        return False, f"listener S{bank} stayed SR=14 after the handshake"
    if live_sr == SN_SR_SYN_RECV:
        return False, f"listener S{bank} is stuck in SYN_RECV (SR=16)"
    if live_sr == SN_SR_CLOSE_WAIT:
        return False, f"listener S{bank} reached CLOSE_WAIT before LIVE capture"
    return False, f"listener S{bank} has unexpected LIVE SR={live_sr:02X}"
