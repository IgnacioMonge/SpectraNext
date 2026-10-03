"""Stage a flat, publishable Spectranext HTTPS resource.

The input manifest is product-owned.  Sources are resolved relative to the
manifest; output contains the exact payload, package.json, the HTTP
filesystem index.txt required for browsing, and host-root files so GitHub
Pages returns HTTP 200 for the directory URL the cartridge mounts.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import shutil
from pathlib import Path
from typing import Any

HOST_LISTING_NAMES = frozenset({"index.txt", "package.json"})
HOST_ROOT_NAMES = frozenset({"index.html", ".nojekyll"})
PAGES_INDEX_HTML = (
    "<!DOCTYPE html>\n"
    '<meta charset="utf-8">\n'
    "<title>{resource}</title>\n"
    "<p>{resource} Spectranext resource. "
    "Mount this HTTPS directory and load boot.zx.</p>\n"
)


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            value.update(chunk)
    return value.hexdigest()


def load_manifest(path: Path) -> dict[str, Any]:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"cannot read manifest {path}: {error}") from error
    if not isinstance(manifest, dict):
        raise RuntimeError("manifest root must be an object")
    for field in ("resource", "version", "minimum_firmware", "files"):
        if field not in manifest:
            raise RuntimeError(f"manifest is missing {field!r}")
    if not all(
        isinstance(manifest[field], str) and manifest[field]
        for field in ("resource", "minimum_firmware")
    ):
        raise RuntimeError("resource and minimum_firmware must be strings")
    version = manifest["version"]
    if isinstance(version, dict) and set(version) == {"source"}:
        source = version["source"]
        if not isinstance(source, str) or not source:
            raise RuntimeError("version source must be a non-empty string")
        version_path = (path.resolve().parent / source).resolve()
        try:
            version = version_path.read_text(encoding="ascii").strip()
        except (OSError, UnicodeDecodeError) as error:
            raise RuntimeError(
                f"cannot read version source {version_path}: {error}"
            ) from error
        manifest["version"] = version
    if not isinstance(version, str) or not version:
        raise RuntimeError("version must be a string or a source object")
    if not isinstance(manifest["files"], list) or not manifest["files"]:
        raise RuntimeError("files must be a non-empty list")
    return manifest


def valid_remote_name(name: str) -> bool:
    return (
        bool(name)
        and name not in (".", "..")
        and not name.startswith(".")
        and all(0x21 <= ord(char) <= 0x7E for char in name)
        and "/" not in name
        and "\\" not in name
        and "=" not in name
    )


def stage(manifest_path: Path, output: Path) -> list[Path]:
    manifest_path = manifest_path.resolve()
    manifest = load_manifest(manifest_path)
    seen: set[str] = set()
    sources: list[tuple[Path, str]] = []
    for item in manifest["files"]:
        if not isinstance(item, dict) or set(item) != {"source", "name"}:
            raise RuntimeError("each file needs exactly source and name")
        source_value = item["source"]
        name = item["name"]
        if not isinstance(source_value, str) or not isinstance(name, str):
            raise RuntimeError("file source and name must be strings")
        if not valid_remote_name(name):
            raise RuntimeError(f"unsafe remote filename: {name!r}")
        folded = name.casefold()
        if folded in seen or folded in (HOST_LISTING_NAMES | HOST_ROOT_NAMES):
            raise RuntimeError(f"duplicate or reserved remote filename: {name}")
        seen.add(folded)
        source = (manifest_path.parent / source_value).resolve()
        if not source.is_file():
            raise RuntimeError(f"source file does not exist: {source}")
        sources.append((source, name))

    if not any(name == "boot.zx" for _, name in sources):
        # Case-sensitive hosts (GitHub Pages) serve exactly this spelling.
        raise RuntimeError("published resource must contain remote boot.zx")
    if len(sources) + 1 > 128:
        raise RuntimeError("HTTP filesystem directories support at most 128 entries")
    if output.exists() and any(output.iterdir()):
        raise RuntimeError(f"output directory is not empty: {output}")
    output.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, Any]] = []
    written: list[Path] = []
    for source, name in sources:
        destination = output / name
        shutil.copy2(source, destination)
        entries.append(
            {
                "name": name,
                "size": destination.stat().st_size,
                "sha256": digest(destination),
            }
        )
        written.append(destination)

    public_manifest = {
        "resource": manifest["resource"],
        "version": manifest["version"],
        "minimum_firmware": manifest["minimum_firmware"],
        "files": entries,
    }
    package_path = output / "package.json"
    package_path.write_bytes(
        (json.dumps(public_manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    )
    index_entries = entries + [
        {"name": "package.json", "size": package_path.stat().st_size}
    ]
    index_path = output / "index.txt"
    index_path.write_bytes(
        "".join(
            f"type=file name={item['name']} size={item['size']}\n"
            for item in index_entries
        ).encode("ascii")
    )
    written.extend((package_path, index_path))
    written.extend(write_host_root(output, str(manifest["resource"])))
    return written


def write_host_root(output: Path, resource: str) -> list[Path]:
    """GitHub Pages 404s a directory URL without index.html.

    The cartridge mounts that URL and maps 404 to ENOENT. These files are
    host extras: they are not HTTP-filesystem listing entries and are not
    installed by the SPXI package.
    """
    title = html.escape(resource, quote=True)
    html_path = output / "index.html"
    html_path.write_bytes(PAGES_INDEX_HTML.format(resource=title).encode("utf-8"))
    nojekyll = output / ".nojekyll"
    nojekyll.write_bytes(b"")
    return [html_path, nojekyll]


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("manifest", type=Path)
    result.add_argument("output", type=Path)
    return result


def main() -> int:
    args = parser().parse_args()
    try:
        files = stage(args.manifest, args.output.resolve())
    except RuntimeError as error:
        print(f"error: {error}")
        return 1
    for path in files:
        print(f"{path.name}: {path.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
