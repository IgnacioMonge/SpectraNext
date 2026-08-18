from __future__ import annotations

import importlib.util
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
SPEC = importlib.util.spec_from_file_location(
    "spxn_accept_collector", TOOLS / "accept_collector.py"
)
assert SPEC and SPEC.loader
collector = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(collector)


class AcceptCollectorTests(unittest.TestCase):
    def test_peer_connect_is_delayed_for_pre_trace(self) -> None:
        self.assertEqual(collector.PREPARE_SECONDS, 10.0)

    def test_stale_read_only_tnfs_result_is_removed(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "spxn-accept.bin"
            path.write_bytes(b"stale")
            path.chmod(stat.S_IREAD)
            with mock.patch.object(collector, "RESULT_PATH", path):
                collector.remove_stale_result()
            self.assertFalse(path.exists())

    def test_pre_trace_is_recognized_before_connect_back(self) -> None:
        raw = b"ACPT" + bytes((4, 2, 0x15, 0x20, 0, 0x14, 0, 0, 0, 0, 0, 4))
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "spxn-accept.bin"
            path.write_bytes(raw)
            with mock.patch.object(collector, "RESULT_PATH", path):
                result = collector.result_if_present()
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result[0], "prepared")


if __name__ == "__main__":
    unittest.main()
