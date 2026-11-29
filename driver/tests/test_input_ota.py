"""Exercise controller input and identity handlers from unpacked official OTAs."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from test_rom_dispatch import symbols
from test_spxf_space_rom import execute


def review(work, image, sym, root):
    manifest = json.loads((root / "manifest.json").read_text())
    ops = {op["op"]: op["handler"] for op in manifest["controller_ops"]}
    page = (root / "z80/controller_page48.bin").read_bytes()
    image[0x2000 : 0x2000 + len(page)] = page
    for op in (15, 14, 23):
        if op == 23 and root.name in {"1.5-540277fd", "1.6-5fa04408"}:
            assert op not in ops
            continue
        for action, failure in (
            [(0, 0)] if op == 15 else [(0, 0), (0, 1)] + ([(1, 0)] if op == 23 else [])
        ):
            data = image.copy()
            start = ops[op]
            data[sym["handler"] : sym["handler"] + 2] = start.to_bytes(2, "little")
            out = sym["output"]
            data[out : out + 33] = b"\xcc" * 33
            data[out] = action
            data[sym["failure"]] = failure
            if op != 15:
                # The ROM retains its real input, copy count and carry path.
                call = data.index(b"\xcd", start, start + 12)
                submit = int.from_bytes(data[call + 1 : call + 3], "little")
                data[submit : submit + 3] = b"\xc3" + sym["submit"].to_bytes(
                    2, "little"
                )
            result = execute(work, data, sym, "boot")
            assert result[sym["carry"]] == failure
            if op == 15:
                version = result[out : out + 32].split(b"\0", 1)[0].decode()
                expected_version = {"1.6-5fa04408": "1.5-64bb0624"}.get(
                    root.name, root.name
                )
                assert version == expected_version, (root.name, version)
            else:
                assert result[sym["command"]] == op
                if op == 23:
                    assert result[sym["action"]] == action
                count = 8 if op == 14 else 2
                expected = (
                    data[sym["reply"] : sym["reply"] + count]
                    if not failure
                    else data[out : out + count]
                )
                assert result[out : out + count] == expected
                assert result[out + count] == 0xCC
    print(f"{root.name} controller identity and input ABI: PASS")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test_input_ota.py UNPACKED_FIRMWARE [UNPACKED_FIRMWARE ...]")
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        fixture = Path(__file__).with_name("input_ota_fixture.asm").resolve()
        subprocess.run(
            [
                shutil.which("z88dk-z80asm"),
                "-b",
                "-m",
                f"-O{work}",
                "-oinput",
                str(fixture),
            ],
            check=True,
        )
        sym = symbols((work / "input.map").read_text())
        code = (work / "input_code_user.bin").read_bytes()
        image = bytearray(65536)
        image[0x6000 : 0x6000 + len(code)] = code
        for arg in sys.argv[1:]:
            review(work, image, sym, Path(arg))
