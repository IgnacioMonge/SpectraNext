from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "check_accept_artifact.py"
SPEC = importlib.util.spec_from_file_location("spxn_accept_artifact", MODULE_PATH)
assert SPEC and SPEC.loader
artifact = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(artifact)


def fixture() -> tuple[str, bytes, str]:
    code = bytearray(0x80)
    live = artifact.ORG + 0x10
    call = artifact.ORG + 0x30
    returned = artifact.ORG + 0x40
    code[0x10:0x13] = artifact.CALL_POPPAGEA
    code[0x13:0x16] = artifact.CALL_PAGEOUT
    code[0x16:0x1B] = bytes((0xF1, 0xE2, 0x1B, 0x80, 0xFB))
    code[0x20:0x24] = artifact.BORDER_YELLOW
    code[0x2A:0x33] = bytes((0x3A, 0x55, 0x88, 0x21, 0x09, 0x3E, 0xCD, 0xFA, 0x3F))
    accept_map = "\n".join(
        (
            f"_spxn_accept_probe = ${artifact.ORG:04X}",
            f"_spxn_accept_live_observed = ${live:04X}",
            f"_spxn_accept_call_site = ${call:04X}",
            f"_spxn_accept_returned = ${returned:04X}",
            "_spxn_proof_listen_fd = $8100",
            "_spxn_accept = $8200",
            "_trace = $8800",
        )
    )
    return accept_map, bytes(code), "_spxn_accept = $8200"


class AcceptArtifactTests(unittest.TestCase):
    def test_valid_critical_sequence_passes(self) -> None:
        accept_map, code, normal_map = fixture()
        self.assertEqual(
            artifact.validate_accept_artifact(accept_map, code, normal_map), []
        )

    def test_fd_map_gate_is_rejected(self) -> None:
        accept_map, code, normal_map = fixture()
        errors = artifact.validate_accept_artifact(
            accept_map + "\nFD_MAP = $3F14", code, normal_map
        )
        self.assertTrue(any("FD_MAP" in error for error in errors))

    def test_accessor_cannot_leak_into_normal_build(self) -> None:
        accept_map, code, normal_map = fixture()
        errors = artifact.validate_accept_artifact(
            accept_map, code, normal_map + "\n_spxn_proof_listen_fd = $8100"
        )
        self.assertTrue(any("normal TAP" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
