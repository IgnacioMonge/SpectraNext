from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "proof_dump.py"
SPEC = importlib.util.spec_from_file_location("spxn_proof_dump", MODULE_PATH)
assert SPEC and SPEC.loader
proof_dump = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(proof_dump)


WINDOWS_HARDWARE_DUMP = bytes.fromhex(
    "02 00 00 22 21 00 00 14 00 00 00 00 00 00 00 00 14 20 15 80 80 "
    "02 00 00 22 21 00 01 17 00 00 00 00 00 00 00 00 14 20 15 80 80"
)


class ProofDumpTests(unittest.TestCase):
    def test_windows_hardware_dump_proves_listener_transition(self) -> None:
        valid, diagnosis = proof_dump.classify_dump(WINDOWS_HARDWARE_DUMP)
        self.assertTrue(valid)
        self.assertIn("SR=14->17", diagnosis)

    def test_missing_listener_transition_fails(self) -> None:
        raw = bytearray(WINDOWS_HARDWARE_DUMP)
        raw[21 + 4 + 3] = 0x14
        valid, diagnosis = proof_dump.classify_dump(bytes(raw))
        self.assertFalse(valid)
        self.assertIn("stayed SR=14", diagnosis)

    def test_invisible_child_socket_is_reported(self) -> None:
        raw = bytearray(WINDOWS_HARDWARE_DUMP)
        raw[21 + 4 + 3] = 0x14
        raw[21 + 8 + 3] = 0x17
        valid, diagnosis = proof_dump.classify_dump(bytes(raw))
        self.assertFalse(valid)
        self.assertIn("S2 reached SR=17", diagnosis)

    def test_wrong_length_fails(self) -> None:
        valid, diagnosis = proof_dump.classify_dump(b"short")
        self.assertFalse(valid)
        self.assertIn("invalid dump length", diagnosis)


if __name__ == "__main__":
    unittest.main()
