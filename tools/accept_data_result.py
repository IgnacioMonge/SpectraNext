"""Validate the two traces from the accepted-fd Q -> R hardware proof."""

from __future__ import annotations


TRACE_SIZE = 16
MAGIC = b"ACPD"

STAGE_ACCEPTED = 1
STAGE_POLLED = 2
STAGE_RECEIVED = 3
STAGE_SENT = 4
INVALID_BASE = 0xE0

SPXN_POLLIN = 0x04

STATUS_ACCEPTED = "accepted"
STATUS_SUCCESS = "success"
STATUS_INCOMPLETE = "incomplete"
STATUS_INVALID = "invalid"


def classify_accept_data_result(raw: bytes) -> tuple[str, str]:
    if len(raw) != TRACE_SIZE:
        return STATUS_INVALID, f"invalid trace length {len(raw)} (expected {TRACE_SIZE})"
    if raw[:4] != MAGIC:
        return STATUS_INVALID, "invalid trace magic"

    stage = raw[4]
    listener_fd = raw[5]
    conn_fd = raw[6]
    accept_result = raw[7]
    rom_error = raw[8]
    poll_flags = raw[9]
    recv_count = raw[10]
    recv_byte = raw[11]
    send_count = raw[12]
    return_saved = raw[13]
    failure = raw[14]
    stage_copy = raw[15]

    if stage != stage_copy:
        return STATUS_INVALID, f"torn trace stage {stage:02X}/{stage_copy:02X}"
    if stage >= INVALID_BASE or failure:
        reason = failure or stage
        return STATUS_INVALID, f"data proof stopped at failure {reason:02X}"
    if stage not in (STAGE_ACCEPTED, STAGE_POLLED, STAGE_RECEIVED, STAGE_SENT):
        return STATUS_INVALID, f"unknown proof stage {stage:02X}"
    if accept_result != 0:
        return STATUS_INVALID, (
            f"ACCEPT result {accept_result:02X}, ROM error {rom_error:02X}"
        )
    if conn_fd == 0xFF or conn_fd == listener_fd:
        return STATUS_INVALID, (
            f"invalid accepted fd {conn_fd:02X} for listener {listener_fd:02X}"
        )

    identity = f"listener fd {listener_fd:02X} -> accepted fd {conn_fd:02X}"
    if stage == STAGE_ACCEPTED:
        return STATUS_ACCEPTED, identity
    if stage < STAGE_SENT:
        return STATUS_INCOMPLETE, f"{identity}; stopped at stage {stage}"
    if not poll_flags & SPXN_POLLIN:
        return STATUS_INVALID, f"final trace lacks POLLIN ({poll_flags:02X})"
    if recv_count != 1 or recv_byte != ord("Q"):
        return STATUS_INVALID, (
            f"invalid receive count/byte {recv_count:02X}/{recv_byte:02X}"
        )
    if send_count != 1:
        return STATUS_INVALID, f"invalid send count {send_count:02X}"
    if return_saved != 1:
        return STATUS_INVALID, "return trace was not persisted before data exchange"
    return STATUS_SUCCESS, f"{identity}; POLLIN, RECV Q, SEND R"
