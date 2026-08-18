from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "accept_data_result.py"
SPEC = importlib.util.spec_from_file_location("spxn_accept_data_result", MODULE_PATH)
assert SPEC and SPEC.loader
result = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(result)


def trace(
    *, stage: int = 1, conn_fd: int = 0x23, accept_result: int = 0,
    poll_flags: int = 0, recv_count: int = 0, recv_byte: int = 0,
    send_count: int = 0, return_saved: int = 0, failure: int = 0
) -> bytes:
    return b"ACPD" + bytes(
        (
            stage, 0x16, conn_fd, accept_result, 0, poll_flags,
            recv_count, recv_byte, send_count, return_saved, failure, stage,
        )
    )


class AcceptDataResultTests(unittest.TestCase):
    def test_return_trace_records_distinct_accepted_fd(self) -> None:
        status, diagnosis = result.classify_accept_data_result(trace())
        self.assertEqual(status, result.STATUS_ACCEPTED)
        self.assertIn("16 -> accepted fd 23", diagnosis)

    def test_final_trace_requires_q_to_r_path(self) -> None:
        status, diagnosis = result.classify_accept_data_result(
            trace(
                stage=4,
                poll_flags=4,
                recv_count=1,
                recv_byte=ord("Q"),
                send_count=1,
                return_saved=1,
            )
        )
        self.assertEqual(status, result.STATUS_SUCCESS)
        self.assertIn("RECV Q, SEND R", diagnosis)

    def test_listener_fd_cannot_be_reused_as_accepted_fd(self) -> None:
        status, diagnosis = result.classify_accept_data_result(trace(conn_fd=0x16))
        self.assertEqual(status, result.STATUS_INVALID)
        self.assertIn("invalid accepted fd", diagnosis)

    def test_failure_stage_is_decisive(self) -> None:
        status, diagnosis = result.classify_accept_data_result(
            trace(stage=0xE6, failure=0xE6)
        )
        self.assertEqual(status, result.STATUS_INVALID)
        self.assertIn("E6", diagnosis)

    def test_final_trace_rejects_wrong_byte(self) -> None:
        status, diagnosis = result.classify_accept_data_result(
            trace(
                stage=4,
                poll_flags=4,
                recv_count=1,
                recv_byte=ord("X"),
                send_count=1,
                return_saved=1,
            )
        )
        self.assertEqual(status, result.STATUS_INVALID)
        self.assertIn("receive", diagnosis)


if __name__ == "__main__":
    unittest.main()

