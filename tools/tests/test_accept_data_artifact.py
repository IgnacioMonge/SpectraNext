from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path


TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
MODULE_PATH = TOOLS / "check_accept_data_artifact.py"
SPEC = importlib.util.spec_from_file_location("spxn_accept_data_artifact", MODULE_PATH)
assert SPEC and SPEC.loader
artifact = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(artifact)


def fixture() -> tuple[str, bytes, str]:
    code = bytearray(0x200)
    accept = artifact.ORG + 0x40
    hlcall = artifact.ORG + 0x150
    code[0x50:0x56] = bytes((0x21, 0x09, 0x3E, 0xCD, 0x50, 0x81))
    data_map = "\n".join(
        (
            f"_spxn_accept = ${accept:04X}",
            f"_spxn_rom_hlcall = ${hlcall:04X}",
            "_spxn_proof_listen_fd = $8020",
            "_spxn_proof_conn_fd = $8025",
            "_main = $8100",
            "_trace = $8800",
        )
    )
    normal_map = "\n".join(
        (
            f"_spxn_accept = ${accept:04X}",
            f"_spxn_rom_hlcall = ${hlcall:04X}",
        )
    )
    return data_map, bytes(code), normal_map


class AcceptDataArtifactTests(unittest.TestCase):
    def test_production_accept_sequence_passes(self) -> None:
        data_map, code, normal_map = fixture()
        self.assertEqual(
            artifact.validate_accept_data_artifact(
                data_map, code, normal_map, code
            ), []
        )

    def test_proof_accessors_cannot_leak(self) -> None:
        data_map, code, normal_map = fixture()
        errors = artifact.validate_accept_data_artifact(
            data_map, code, normal_map + "\n_spxn_proof_conn_fd = $8000", code
        )
        self.assertTrue(any("leaked" in error for error in errors))

    def test_rom_accept_call_is_required(self) -> None:
        data_map, code, normal_map = fixture()
        errors = artifact.validate_accept_data_artifact(
            data_map,
            code.replace(artifact.ROM_ACCEPT, b"\x21\x08\x3e"),
            normal_map,
            code,
        )
        self.assertTrue(any("ROM_ACCEPT" in error for error in errors))

    def test_normal_tap_must_contain_accept_call(self) -> None:
        data_map, code, normal_map = fixture()
        bad = code.replace(artifact.ROM_ACCEPT, b"\x21\x08\x3e")
        errors = artifact.validate_accept_data_artifact(
            data_map, code, normal_map, bad
        )
        self.assertTrue(any("normal TAP" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
