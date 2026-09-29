"""Static and assembler gate for the reusable SPXI v2 installer runtime.

The runtime's validation is exercised end to end by test_installer_harness.py,
which runs every malformed package through the real image and the mock ROM.
"""

from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY))
from tools import installer_package  # noqa: E402


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "spectranext_installer.asm"
MODULES = tuple(ROOT.glob("installer_*.asm"))


def map_symbol(text: str, name: str) -> int:
    match = re.search(
        rf"^{re.escape(name)}\s*=\s*\$([0-9A-Fa-f]+)\b", text, re.MULTILINE
    )
    if match is None:
        raise SystemExit(f"installer map is missing {name}")
    return int(match.group(1), 16)


def main() -> int:
    text = "\n".join(path.read_text(encoding="ascii") for path in (SOURCE,) + MODULES)
    for forbidden in ("DEMOAPP1", "SJPK", "SJVR", "CLEAR42", "boot.zx", "/CFG"):
        if forbidden in text:
            raise SystemExit(f"product/full-screen/reserved string leaked: {forbidden}")
    if "$3F6F" in text or "CURRENT_MOUNTPOINT" in text:
        raise SystemExit(
            "installer must inherit the source without reading paged ROM state"
        )
    for contract in (
        "defc RESERVEPAGE = $3E9F",
        "defc FREEPAGE = $3EA2",
        "defc SRAM_WINDOW = $1000",
        "defc WORK_BASE = $7000",
        "defc IO_CHUNK = 1024",
        "ld de,OUT_BASE\n    ld hl,READ",
        "call sram_reserve",
        "call sram_release",
        "call validate_package",
        "jp validate_layout",
        "call dzx0_standard",
        "call crc_table_init",
        # RESERVEPAGE consumes A as the owner tag it writes into the ROM
        # allocation table, where zero means "free".
        "ld a,SRAM_OWNER_TAG",
        # The ROM keeps the displaced Page A on the Z80 stack between the pair,
        # so both halves must be reached by CALL from one frame.
        "call PUSHPAGEA",
        "call POPPAGEA",
    ):
        if contract not in text:
            raise SystemExit(f"installer SRAM contract is missing: {contract}")
    # SPXI v2 stages only in SRAM: no package copy is ever written to XFS.
    for forbidden in ("INSTALL_TEMP_PATH", "COPY_BUFFER", "VERIFY_BUFFER"):
        if forbidden in text:
            raise SystemExit(f"installer still stages through XFS or RAM: {forbidden}")
    for forbidden in ("jp PUSHPAGEA", "jp POPPAGEA", "SRAM_FIRST_PAGE"):
        if forbidden in text:
            raise SystemExit(f"installer SRAM contract is violated: {forbidden}")
    owner = re.search(r"defc SRAM_OWNER_TAG\s*=\s*(\S+)", text)
    if owner is None or owner.group(1) in ("0", "$00", "'\0'"):
        raise SystemExit("the SRAM owner tag must be a non-zero byte")
    assembler = shutil.which("z88dk-z80asm")
    if assembler is None:
        raise SystemExit("z88dk-z80asm not found")
    with tempfile.TemporaryDirectory(prefix="spxi-installer-") as work:
        result = subprocess.run(
            [assembler, "-b", "-m", "-s", f"-O{work}", "-oinstaller", str(SOURCE)],
            cwd=work,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            raise SystemExit((result.stdout + result.stderr).strip())
        binary = Path(work) / "installer_code_user.bin"
        if not binary.is_file() or binary.stat().st_size < 256:
            raise SystemExit("installer artifact is missing or implausibly small")
        size = binary.stat().st_size
        capacity = installer_package.WORK_BASE - installer_package.INSTALLER_ADDR
        if size > capacity:
            raise SystemExit(
                f"installer artifact exceeds its {capacity}-byte image budget: {size}"
            )
        map_text = (Path(work) / "installer.map").read_text(encoding="utf-8")
        package_path = map_symbol(map_text, "INSTALL_PACKAGE_PATH")
        replace_path = map_symbol(map_text, "INSTALL_REPLACE_PATH")
        data_tail = map_symbol(map_text, "__data_user_tail")
        if "bar_targets" in text or "bar_targets" in map_text:
            raise SystemExit("installer still exposes the fixed bar_targets contract")
        if package_path < 0x4000 or replace_path < 0x4000:
            raise SystemExit(
                "installer paths must live in Spectrum RAM "
                f"(${package_path:04X}, ${replace_path:04X})"
            )
        if data_tail > installer_package.WORK_BASE:
            raise SystemExit(
                f"installer image ${data_tail:04X} overlaps the work area "
                f"${installer_package.WORK_BASE:04X}"
            )
        expected_geometry = (
            installer_package.WORK_BASE,
            installer_package.CRC_TABLE,
            installer_package.OUT_BASE,
            installer_package.BLOCK_CAPACITY,
        )
        actual_geometry = tuple(
            map_symbol(map_text, name)
            for name in ("WORK_BASE", "CRC_TABLE", "OUT_BASE", "BLOCK_CAPACITY")
        )
        if actual_geometry != expected_geometry:
            raise SystemExit(
                "installer RAM map differs from the host package geometry: "
                f"{actual_geometry!r} != {expected_geometry!r}"
            )
    for required in (
        "ld hl,install_identity\n    call ui_status",
        "call fetch_progress",
        "ld a,PROGRESS_FETCHED_TARGET\n    call progress_set_target",
        "progress_entry:",
        "call progress_complete\n    ld hl,status_ready",
        "call ui_status\n    call ready_hold",
    ):
        if required not in text:
            raise SystemExit(f"installer user-visible progress contract missing: {required}")
    for forbidden in (
        "status_checking:",
        "status_cleanup:",
        "progress_step_no",
        "status_prepare:",
    ):
        if forbidden in text:
            raise SystemExit(f"installer exposes internal progress state: {forbidden}")
    counts = ", ".join(
        f"{path.name}={len(path.read_text(encoding='ascii').splitlines())} lines"
        for path in (SOURCE,) + MODULES
    )
    print(f"SPXI installer static/artifact check: PASS ({size} bytes; {counts})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
