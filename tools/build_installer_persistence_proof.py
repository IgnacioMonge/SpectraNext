"""Build the two SPXI resources for the update-persistence hardware proof."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from tools import build_installer, installer_package


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "driver" / "build" / "installer-persistence-proof"
SCREEN = ROOT / "docs" / "assets" / "installer-screen-template.scr"
STEM = "UPDP"
FILLER_SIZE = 22_500
THREE_PAGE_MIN = (
    installer_package.SPLIT_PRIMARY_PACKAGE_SIZE
    + 2 * installer_package.SRAM_WINDOW
    - 1024
)


def proof_tap(message: str) -> bytes:
    program = build_installer._basic_line(10, b'\xf5"' + message.encode("ascii") + b'"')
    return build_installer._build_image(program, STEM)


def manifest(root: Path, version: str, message: str) -> Path:
    (root / "VERSION").write_text(version + "\n", encoding="ascii")
    (root / f"{STEM}.tap").write_bytes(proof_tap(message))
    for suffix in ("A", "B"):
        (root / f"{STEM}.{suffix}").write_bytes(
            hashlib.shake_256(f"SPXI {version} {suffix}".encode("ascii")).digest(
                FILLER_SIZE
            )
        )
    (root / "loading.scr").write_bytes(SCREEN.read_bytes())
    path = root / "installer.json"
    path.write_text(
        json.dumps(
            {
                "resource": "Installer persistence proof",
                "stem": STEM,
                "version": {"source": "VERSION"},
                "minimum_firmware": "0.9-6fc153a3",
                "screen": {"source": "loading.scr", "placement": "bottom"},
                "launch": {"tap": f"{STEM}.tap"},
                "files": [
                    {"source": f"{STEM}.tap", "name": f"{STEM}.tap", "role": "TAPE"},
                    {"source": f"{STEM}.A", "name": f"{STEM}.A", "role": "DATA"},
                    {"source": f"{STEM}.B", "name": f"{STEM}.B", "role": "DATA"},
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def check_resource(root: Path, message: str) -> tuple[int, str]:
    package_path = root / f"{STEM}.PKG"
    package = package_path.read_bytes()
    if not THREE_PAGE_MIN < len(package) <= installer_package.MAX_PACKAGE_SIZE:
        raise RuntimeError(
            f"{root.name} package {len(package)} does not require exactly three SRAM pages"
        )
    entries = {entry.name: entry.data for entry in installer_package.decode_package(package)}
    if entries[f"{STEM}.tap"] != proof_tap(message):
        raise RuntimeError(f"{root.name} launch TAP is stale")
    return len(package), hashlib.sha256(package).hexdigest().upper()


def main() -> int:
    if OUTPUT.exists():
        raise RuntimeError(f"proof output already exists; remove with driver clean: {OUTPUT}")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    results: list[tuple[str, int, str]] = []
    with tempfile.TemporaryDirectory(prefix="spxi-persistence-", dir=OUTPUT.parent) as raw:
        staging = Path(raw) / OUTPUT.name
        for name, version, message in (
            ("base", "1.0.0", "BASE PASS"),
            ("update", "1.0.1", "UPDATE PASS"),
        ):
            inputs = Path(raw) / f"{name}-inputs"
            inputs.mkdir()
            output = staging / name
            build_installer.build(manifest(inputs, version, message), output)
            size, digest = check_resource(output, message)
            results.append((name, size, digest))
        staging.rename(OUTPUT)
    for name, size, digest in results:
        print(f"{name:6} {size} bytes SHA-256 {digest}")
    print(f"resources: {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
