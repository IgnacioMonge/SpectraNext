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
    "spxn_accept_data_collector", TOOLS / "accept_data_collector.py"
)
assert SPEC and SPEC.loader
collector = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(collector)


class AcceptDataCollectorTests(unittest.TestCase):
    def test_stale_distinct_results_are_removed(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            returned = root / "return.bin"
            data = root / "data.bin"
            for path in (returned, data):
                path.write_bytes(b"stale")
                path.chmod(stat.S_IREAD)
            with mock.patch.object(collector, "RETURN_PATH", returned):
                with mock.patch.object(collector, "DATA_PATH", data):
                    collector.remove_stale_results()
            self.assertFalse(returned.exists())
            self.assertFalse(data.exists())

    def test_default_timeout_allows_operator_setup(self) -> None:
        with mock.patch.object(sys, "argv", ["accept_data_collector.py", "--help"]):
            self.assertEqual(collector.PREPARE_SECONDS, 3.0)


if __name__ == "__main__":
    unittest.main()

