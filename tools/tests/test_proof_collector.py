from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import proof_collector


RAW_SNAPSHOTS = bytes.fromhex(
    "02 00 00 22 21 00 00 14 00 00 00 00 00 00 00 00 14 20 15 80 80 "
    "02 00 00 22 21 00 01 17 00 00 00 00 00 00 00 00 14 20 15 80 80"
)


class ProofCollectorTests(unittest.TestCase):
    def test_versioned_dump_requires_phase_b_outcome_flags(self) -> None:
        valid, diagnosis = proof_collector.classify_register_dump(
            RAW_SNAPSHOTS + bytes((1, 3))
        )
        self.assertTrue(valid)
        self.assertIn("flags 03", diagnosis)

        valid, diagnosis = proof_collector.classify_register_dump(
            RAW_SNAPSHOTS + bytes((1, 1))
        )
        self.assertFalse(valid)
        self.assertIn("lack POLLCON/refusal", diagnosis)

    def test_version_and_length_are_machine_checked(self) -> None:
        valid, diagnosis = proof_collector.classify_register_dump(
            RAW_SNAPSHOTS + bytes((2, 3))
        )
        self.assertFalse(valid)
        self.assertIn("unsupported dump version", diagnosis)

        valid, diagnosis = proof_collector.classify_register_dump(RAW_SNAPSHOTS)
        self.assertFalse(valid)
        self.assertIn("invalid dump length", diagnosis)

    def test_dump_watcher_does_not_stop_on_partial_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "spxn-regdump.bin"
            received = threading.Event()
            valid = threading.Event()
            worker = threading.Thread(
                target=proof_collector.watch_register_dump,
                args=(path, 2, received, valid),
            )
            worker.start()
            path.write_bytes(RAW_SNAPSHOTS)
            time.sleep(0.35)
            self.assertFalse(valid.is_set())
            path.write_bytes(RAW_SNAPSHOTS + bytes((1, 3)))
            worker.join(1.5)
            self.assertTrue(received.is_set())
            self.assertTrue(valid.is_set())

    @unittest.skipIf(os.name == "nt", "Unix permission-mode regression")
    def test_dump_watcher_recovers_tnfs_owner_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "spxn-regdump.bin"
            path.write_bytes(RAW_SNAPSHOTS + bytes((1, 3)))
            path.chmod(0o005)
            received = threading.Event()
            valid = threading.Event()
            worker = threading.Thread(
                target=proof_collector.watch_register_dump,
                args=(path, 2, received, valid),
            )
            worker.start()
            worker.join(1.5)
            self.assertTrue(received.is_set())
            self.assertTrue(valid.is_set())
            self.assertTrue(path.stat().st_mode & 0o600)


if __name__ == "__main__":
    unittest.main()
