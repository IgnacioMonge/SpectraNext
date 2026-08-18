from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "accept_result.py"
SPEC = importlib.util.spec_from_file_location("spxn_accept_result", MODULE_PATH)
assert SPEC and SPEC.loader
accept_result = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(accept_result)


def trace(
    *, stage: int = 4, flags: int = 0, live_ir: int = 0,
    live_sr: int = 0, accept_a: int = 0, invalid: int = 0
) -> bytes:
    return b"ACPT" + bytes(
        (
            stage, 2, 0x15, 0x20, 0, 0x14, live_ir, live_sr,
            flags, accept_a, invalid, stage,
        )
    )


class AcceptResultTests(unittest.TestCase):
    def test_pre_trace_proves_listener_identity(self) -> None:
        status, diagnosis = accept_result.classify_accept_result(trace())
        self.assertEqual(status, accept_result.STATUS_PREPARED)
        self.assertIn("listener fd 02", diagnosis)
        self.assertIn("bank 15", diagnosis)

    def test_success_requires_live_state_and_new_fd(self) -> None:
        status, diagnosis = accept_result.classify_accept_result(
            trace(stage=7, flags=3, live_ir=1, live_sr=0x17, accept_a=3)
        )
        self.assertEqual(status, accept_result.STATUS_SUCCESS)
        self.assertIn("returned fd 03", diagnosis)

    def test_rom_carry_is_a_decisive_return(self) -> None:
        status, diagnosis = accept_result.classify_accept_result(
            trace(stage=7, flags=7, live_ir=1, live_sr=0x17, accept_a=0xFA)
        )
        self.assertEqual(status, accept_result.STATUS_RETURNED)
        self.assertIn("returned carry", diagnosis)

    def test_missing_live_precondition_is_invalid(self) -> None:
        status, diagnosis = accept_result.classify_accept_result(
            trace(stage=7, flags=3, live_ir=0, live_sr=0x14, accept_a=3)
        )
        self.assertEqual(status, accept_result.STATUS_INVALID)
        self.assertIn("invalid LIVE", diagnosis)

    def test_invalid_stage_is_reported(self) -> None:
        status, diagnosis = accept_result.classify_accept_result(
            trace(stage=0xE4, invalid=0xE4)
        )
        self.assertEqual(status, accept_result.STATUS_INVALID)
        self.assertIn("stage E4", diagnosis)

    def test_torn_trace_is_invalid(self) -> None:
        raw = bytearray(trace())
        raw[15] = 3
        status, diagnosis = accept_result.classify_accept_result(bytes(raw))
        self.assertEqual(status, accept_result.STATUS_INVALID)
        self.assertIn("torn trace", diagnosis)


if __name__ == "__main__":
    unittest.main()
