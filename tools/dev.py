#!/usr/bin/env python3
"""Cross-platform development commands for the Spectranext workspace.

Python 3.9+ and the standard library are enough.  Platform-specific launchers
may delegate here, but this file owns discovery, paths, downloads and commands.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import http.server
import ipaddress
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Iterable, Optional

try:
    from tools import package_resource as _package_resource
    from tools import port_pipeline as _port_pipeline
except ImportError:  # Direct execution from tools/.
    import package_resource as _package_resource  # type: ignore[no-redef]
    import port_pipeline as _port_pipeline  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
SERVE = ROOT / "serve"
DRIVER = ROOT / "driver"
MAKE_PYTHON = f'PYTHON="{Path(sys.executable).resolve().as_posix()}"'
TNFSD_VERSION = "v24.0522.1"
TNFSD_RELEASE = "https://github.com/FujiNetWIFI/tnfsd/releases/download"
FUSEX_VERSION = "1.10.1-fusex-0.3"
FUSEX_RELEASE = "https://github.com/speccytools/fusex/releases/download"
FUSEX_WINDOWS_ASSET = f"fusex-{FUSEX_VERSION}-windows-x64.zip"
FUSEX_WINDOWS_SHA256 = (
    "549bb313fe3f43d72d7c0e94c883e1893e922fef766382fb8ae83fa3c9ee2efa"
)
FUSEX_INSTALL = TOOLS / "fusex" / FUSEX_VERSION / "win32"
FUSEX_PROFILE = TOOLS / "fusex" / FUSEX_VERSION / "profile"
SPECTRANET_ROM_LENGTH = 0x20000
SPECTRANET_CONFIG_OFFSET = 0x1F000
SPECTRANET_CONFIG_SIZE = 0x1000
SPECTRANET_AUTO_MOUNT_SECTION = 0x01FF
SPECTRANET_MOUNT_RESOURCE_ITEM = 0x00
SPECTRANET_AUTO_BOOT_ITEM = 0x81
SPECTRANET_INDEX_HANDLER = b"\xed\x7b\xfe\x38\xd1\x21\x00\xdb\xef"


def host_system() -> str:
    value = platform.system().lower()
    return {"darwin": "macos", "windows": "win", "linux": "linux"}.get(value, value)


def host_arch() -> str:
    value = platform.machine().lower()
    # Some stripped Windows environments omit PROCESSOR_ARCHITECTURE and make
    # platform.machine() return an empty string. The official Windows TNFS
    # release is x64; pointer width is a safe fallback for that host only.
    if not value and host_system() == "win" and sys.maxsize > 2**32:
        value = "amd64"
    return {
        "aarch64": "arm64",
        "amd64": "x64",
        "x86_64": "x64",
    }.get(value, value)


def tnfs_asset(system: Optional[str] = None, arch: Optional[str] = None) -> str:
    system = system or host_system()
    arch = arch or host_arch()
    supported = {
        ("linux", "x64"),
        ("macos", "arm64"),
        ("macos", "x64"),
        ("win", "x64"),
    }
    if (system, arch) not in supported:
        raise RuntimeError(
            f"no prebuilt tnfsd for {system}-{arch}; build the official source"
        )
    return f"tnfsd-{TNFSD_VERSION}_{system}-{arch}.zip"


def executable(names: Iterable[str]) -> Optional[Path]:
    for name in names:
        found = shutil.which(name)
        if found:
            return Path(found).resolve()
    return None


def find_tnfsd(explicit: Optional[str] = None) -> Optional[Path]:
    configured = explicit or os.environ.get("TNFSD")
    if configured:
        path = Path(configured).expanduser().resolve()
        return path if path.is_file() else None

    found = executable(("tnfsd.exe", "tnfsd"))
    if found:
        return found

    install = TOOLS / "tnfsd" / TNFSD_VERSION / f"{host_system()}-{host_arch()}"
    wanted = {"tnfsd", "tnfsd.exe"}
    if install.is_dir():
        for path in sorted(install.rglob("*")):
            if path.is_file() and path.name.lower() in wanted:
                return path.resolve()
    return None


def find_fusex(explicit: Optional[str] = None) -> Optional[Path]:
    configured = explicit or os.environ.get("FUSEX_EXE")
    if configured:
        path = Path(configured).expanduser()
        return path.resolve() if path.is_file() else None

    local = FUSEX_INSTALL / "fuse.exe"
    if local.is_file():
        return local.resolve()

    if host_system() == "win":
        return None

    candidates = []
    # `fuse` is also the generic userspace-filesystem command on POSIX. Never
    # accept that unrelated executable as FuseX.
    found = executable(("fusex",))
    if found:
        candidates.append(found)

    home = Path.home()
    if host_system() == "macos":
        candidates.extend(
            [
                Path("/Applications/FuseX.app/Contents/MacOS/fuse"),
                Path("/Applications/FuseX.app/Contents/MacOS/FuseX"),
                home / "Applications/FuseX.app/Contents/MacOS/fuse",
            ]
        )
    for path in candidates:
        if path.is_file():
            return path.resolve()
    return None


def find_ramfs(explicit: Optional[str] = None) -> Optional[Path]:
    configured = explicit or os.environ.get("FUSEX_RAMFS")
    if configured:
        return Path(configured).expanduser().resolve()

    # Development state belongs to the repository profile. A user's global
    # Fuse/FuseX directories may contain unrelated or stale application state.
    local_ramfs = FUSEX_PROFILE / "xfs"
    return local_ramfs.resolve() if local_ramfs.is_dir() else None


def lan_ip(override: Optional[str] = None) -> str:
    configured = override or os.environ.get("SPXN_LAN_IP")
    if configured:
        return str(ipaddress.IPv4Address(configured))

    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # UDP connect selects a route without sending a packet.
        probe.connect(("192.0.2.1", 9))
        address = probe.getsockname()[0]
        if not address.startswith("127."):
            return address
    except OSError:
        pass
    finally:
        probe.close()

    for address in socket.gethostbyname_ex(socket.gethostname())[2]:
        if not address.startswith(("127.", "169.254.")):
            return str(ipaddress.IPv4Address(address))
    raise RuntimeError("no LAN IPv4 address found; set SPXN_LAN_IP")


def firewall_hint(ip: str, port: int, protocol: str) -> str:
    subnet = ipaddress.IPv4Network(f"{ip}/24", strict=False)
    if host_system() == "win":
        name = f"Spectranext {protocol.upper()} {port}"
        return (
            "If Windows Firewall blocks it, run once in elevated PowerShell:\n"
            f"  New-NetFirewallRule -DisplayName '{name}' -Direction Inbound "
            f"-Action Allow -Protocol {protocol.upper()} -LocalPort {port} "
            f"-RemoteAddress {subnet} -Profile Any"
        )
    if host_system() == "linux":
        return (
            "If a host firewall is active, allow the LAN explicitly, for example:\n"
            f"  sudo ufw allow from {subnet} to any port {port} proto {protocol.lower()}"
        )
    return (
        "If the macOS firewall prompts, allow incoming connections for this "
        f"process ({protocol.upper()} {port}, LAN {subnet})."
    )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def install_tnfsd() -> Path:
    current = find_tnfsd()
    if current:
        print(f"tnfsd already available: {current}")
        return current

    asset = tnfs_asset()
    url = f"{TNFSD_RELEASE}/{TNFSD_VERSION}/{asset}"
    destination = TOOLS / "tnfsd" / TNFSD_VERSION / f"{host_system()}-{host_arch()}"
    destination.mkdir(parents=True, exist_ok=True)

    print(f"Downloading {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "SpectraNext-tools"})
    with tempfile.TemporaryDirectory(prefix="spxn-tnfsd-") as temp_dir:
        archive = Path(temp_dir) / asset
        with urllib.request.urlopen(request) as response, archive.open("wb") as output:
            shutil.copyfileobj(response, output)
        with zipfile.ZipFile(archive) as bundle:
            base = destination.resolve()
            for member in bundle.infolist():
                target = (destination / member.filename).resolve()
                if target != base and base not in target.parents:
                    raise RuntimeError(
                        f"unsafe path in TNFS archive: {member.filename}"
                    )
            bundle.extractall(destination)

    binary = find_tnfsd()
    if not binary:
        raise RuntimeError(f"TNFS archive did not contain tnfsd under {destination}")
    if host_system() != "win":
        binary.chmod(binary.stat().st_mode | 0o111)
    print(f"Installed {binary}")
    return binary


def _spectranet_config_items(rom: bytes) -> dict[tuple[int, int], object]:
    if len(rom) != SPECTRANET_ROM_LENGTH:
        raise RuntimeError(
            f"Spectranet ROM must be {SPECTRANET_ROM_LENGTH} bytes, got {len(rom)}"
        )
    config = rom[SPECTRANET_CONFIG_OFFSET : SPECTRANET_CONFIG_OFFSET + SPECTRANET_CONFIG_SIZE]
    total = int.from_bytes(config[0:2], "little")
    if total < 2 or total + 2 > len(config) or config[total : total + 2] != b"\xff\xff":
        raise RuntimeError("FuseX Spectranet ROM has an invalid configuration page")

    items: dict[tuple[int, int], object] = {}
    offset = 2
    while offset < total:
        if offset + 4 > total:
            raise RuntimeError("truncated section in FuseX Spectranet ROM")
        section = int.from_bytes(config[offset : offset + 2], "little")
        section_size = int.from_bytes(config[offset + 2 : offset + 4], "little")
        pointer = offset + 4
        section_end = pointer + section_size
        if section_end > total:
            raise RuntimeError("oversized section in FuseX Spectranet ROM")

        while pointer < section_end:
            item = config[pointer]
            pointer += 1
            item_type = item & 0xC0
            if item_type == 0x00:
                terminator = config.find(b"\0", pointer, section_end)
                if terminator < 0:
                    raise RuntimeError("unterminated string in FuseX Spectranet ROM")
                value: object = config[pointer:terminator].decode("ascii")
                pointer = terminator + 1
            elif item_type == 0x80:
                if pointer >= section_end:
                    raise RuntimeError("truncated byte in FuseX Spectranet ROM")
                value = config[pointer]
                pointer += 1
            elif item_type == 0xC0:
                if pointer + 2 > section_end:
                    raise RuntimeError("truncated integer in FuseX Spectranet ROM")
                value = int.from_bytes(config[pointer : pointer + 2], "little")
                pointer += 2
            else:
                raise RuntimeError("invalid item type in FuseX Spectranet ROM")
            items[(section, item)] = value
        offset = section_end
    return items


def _pristine_fusex_rom(path: Path) -> bytes:
    try:
        rom = path.read_bytes()
    except OSError as error:
        raise RuntimeError(f"cannot read FuseX Spectranet ROM {path}: {error}") from error
    items = _spectranet_config_items(rom)
    mount = items.get(
        (SPECTRANET_AUTO_MOUNT_SECTION, SPECTRANET_MOUNT_RESOURCE_ITEM)
    )
    autoboot = items.get(
        (SPECTRANET_AUTO_MOUNT_SECTION, SPECTRANET_AUTO_BOOT_ITEM), 0
    )
    if mount != "xfs://ram/" or autoboot != 0:
        raise RuntimeError(
            "FuseX ROM is not the required Launcher/menu profile "
            "(xfs://ram/, autoboot disabled)"
        )
    return rom


def _spectranet_autoboot_rom(rom: bytes) -> bytes:
    local = bytearray(rom)
    config_start = SPECTRANET_CONFIG_OFFSET
    total = int.from_bytes(local[config_start : config_start + 2], "little")
    offset = 2
    while offset < total:
        section = int.from_bytes(
            local[config_start + offset : config_start + offset + 2], "little"
        )
        section_size = int.from_bytes(
            local[config_start + offset + 2 : config_start + offset + 4], "little"
        )
        section_end = offset + 4 + section_size
        if section == SPECTRANET_AUTO_MOUNT_SECTION:
            insertion = config_start + section_end
            tail = bytes(local[insertion : config_start + total + 2])
            local[insertion + 2 : insertion + 2 + len(tail)] = tail
            local[insertion : insertion + 2] = bytes(
                (SPECTRANET_AUTO_BOOT_ITEM, 1)
            )
            local[config_start : config_start + 2] = (total + 2).to_bytes(
                2, "little"
            )
            local[
                config_start + offset + 2 : config_start + offset + 4
            ] = (section_size + 2).to_bytes(2, "little")
            return bytes(local)
        offset = section_end
    raise RuntimeError("FuseX ROM has no auto-mount section for test autoboot")


def _spectranet_local_rom(rom: bytes, *, autoboot: bool = False) -> bytes:
    matches = [
        offset
        for offset in range(len(rom))
        if rom.startswith(SPECTRANET_INDEX_HANDLER, offset)
    ]
    # Firmware 1.0 dropped the SN Index module ($DB), so its Launcher has no
    # Resource Index launch site to disable.
    if len(matches) > 1:
        raise RuntimeError(
            "FuseX ROM contains more than one Resource Index launch site"
        )
    local = bytearray(rom)
    if autoboot:
        local = bytearray(_spectranet_autoboot_rom(local))
    elif matches:
        local[matches[0]] = 0xC9
    source_hash = 2166136261
    for byte in rom:
        source_hash = ((source_hash ^ byte) * 16777619) & 0xFFFFFFFF
    return (
        b"FSNROM01"
        + source_hash.to_bytes(4, "big")
        + len(rom).to_bytes(4, "big")
        + local
    )


def _sanitize_fusex_config(profile: Path, *, xml_config: bool = False) -> None:
    config = profile / "fuse.cfg"
    lines = config.read_text(encoding="utf-8").splitlines() if config.is_file() else []
    sanitized: list[str] = []
    required = {
        "autoload": "autoload=0",
        "autosavesettings": "autosavesettings=0",
    }
    written: set[str] = set()
    for line in lines:
        key, separator, _ = line.partition("=")
        option = key.strip().casefold() if separator else ""
        if option in required:
            if option not in written:
                sanitized.append(required[option])
                written.add(option)
        elif option != "tapefile":
            sanitized.append(line)
    sanitized.extend(value for option, value in required.items() if option not in written)
    content = "\n".join(sanitized) + "\n"
    if xml_config:
        original = "\n".join(lines).strip()
        if original.startswith("<"):
            try:
                settings = ET.fromstring(original)
            except ET.ParseError as error:
                raise RuntimeError(f"invalid FuseX XML config: {error}") from error
            if settings.tag != "settings":
                raise RuntimeError("FuseX XML config root must be settings")
        else:
            # Migrate the private INI profile written by earlier tooling.
            settings = ET.Element("settings")
            for line in lines:
                key, separator, value = line.partition("=")
                if separator and key.strip().isidentifier():
                    ET.SubElement(settings, key.strip()).text = value.strip()
        for child in list(settings):
            if child.tag in (*required, "tapefile"):
                settings.remove(child)
        for key in required:
            ET.SubElement(settings, key).text = "0"
        content = ET.tostring(settings, encoding="unicode") + "\n"

    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="\n",
        prefix=".spxn-fuse-",
        dir=str(profile),
        delete=False,
    ) as stream:
        temporary = Path(stream.name)
        stream.write(content)
    try:
        temporary.replace(config)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def prepare_fusex_profile(
    binary: Path, profile: Path = FUSEX_PROFILE, test_tap: Optional[Path] = None
) -> Path:
    source_rom = binary.parent / "roms" / "spectranet.rom"
    local_rom = _spectranet_local_rom(
        _pristine_fusex_rom(source_rom), autoboot=test_tap is not None
    )
    profile.mkdir(parents=True, exist_ok=True)
    xfs = profile / "xfs"
    xfs.mkdir(exist_ok=True)
    if test_tap is not None:
        tools_path = str(TOOLS)
        added_tools_path = tools_path not in sys.path
        if added_tools_path:
            sys.path.insert(0, tools_path)
        try:
            from build_installer import build_local_launcher
        finally:
            if added_tools_path:
                sys.path.remove(tools_path)

        shutil.copyfile(test_tap, xfs / "FUSEX.tap")
        (xfs / "boot.zx").write_bytes(
            build_local_launcher("FUSEX", "FUSEX.tap")
        )
    # Official portable Windows builds with libxml2 use XML; older native
    # Windows packages without it retain their INI config format.
    _sanitize_fusex_config(profile, xml_config=(binary.parent / "libxml2.dll").is_file())
    with tempfile.NamedTemporaryFile(
        prefix=".spxn-spectranet-", dir=str(profile), delete=False
    ) as stream:
        temporary = Path(stream.name)
        stream.write(local_rom)
    try:
        temporary.replace(profile / "spectranet.rom")
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
    return profile


def install_fusex() -> Path:
    if host_system() != "win" or host_arch() != "x64":
        raise RuntimeError(
            "bootstrap-fusex currently supports Windows x64; set FUSEX_EXE "
            "to a platform-native FuseX build"
        )

    binary = FUSEX_INSTALL / "fuse.exe"
    if binary.is_file():
        prepare_fusex_profile(binary)
        print(f"FuseX already available: {binary}")
        return binary.resolve()
    if FUSEX_INSTALL.exists():
        raise RuntimeError(f"incomplete local FuseX install: {FUSEX_INSTALL}")

    url = f"{FUSEX_RELEASE}/{FUSEX_VERSION}/{FUSEX_WINDOWS_ASSET}"
    FUSEX_INSTALL.parent.mkdir(parents=True, exist_ok=True)

    print(f"Downloading {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "SpectraNext-tools"})
    with tempfile.TemporaryDirectory(prefix="spxn-fusex-download-") as temp_dir:
        archive = Path(temp_dir) / FUSEX_WINDOWS_ASSET
        with urllib.request.urlopen(request) as response, archive.open("wb") as output:
            shutil.copyfileobj(response, output)
        actual_hash = sha256(archive)
        if actual_hash != FUSEX_WINDOWS_SHA256:
            raise RuntimeError(
                f"FuseX SHA-256 mismatch: expected {FUSEX_WINDOWS_SHA256}, "
                f"got {actual_hash}"
            )

        with tempfile.TemporaryDirectory(
            prefix=".spxn-fusex-extract-", dir=str(FUSEX_INSTALL.parent)
        ) as extract_dir:
            staging = Path(extract_dir) / "distribution"
            staging.mkdir()
            with zipfile.ZipFile(archive) as bundle:
                for member in bundle.infolist():
                    path = PurePosixPath(member.filename.replace("\\", "/"))
                    if (path.is_absolute() or ".." in path.parts or
                            PureWindowsPath(member.filename).drive):
                        raise RuntimeError(
                            f"unsafe path in FuseX archive: {member.filename}"
                        )
                bundle.extractall(staging)
            staged_binary = staging / "fuse.exe"
            _pristine_fusex_rom(staging / "roms" / "spectranet.rom")
            if not staged_binary.is_file():
                raise RuntimeError("official FuseX package does not contain fuse.exe")
            staging.replace(FUSEX_INSTALL)

    prepare_fusex_profile(binary)
    print(f"Installed {binary}")
    print(f"Profile   {FUSEX_PROFILE} (Launcher/menu, autoboot disabled)")
    return binary.resolve()


def require_fusex(explicit: Optional[str] = None) -> Path:
    binary = find_fusex(explicit)
    if binary:
        return binary
    if not explicit and not os.environ.get("FUSEX_EXE"):
        return install_fusex()
    raise RuntimeError("configured FuseX executable does not exist")


def resolve_root(value: Optional[str]) -> Path:
    root = Path(value).expanduser().resolve() if value else SERVE
    if not root.is_dir():
        raise RuntimeError(f"directory does not exist: {root}")
    return root


def generated_resource(root: Path) -> bool:
    """A packaged resource carries package.json and its own index.txt."""
    return (root / "package.json").is_file() and (root / "index.txt").is_file()


def refresh_http_index(root: Path) -> Path:
    """Keep a packaged resource byte-identical; index loose build folders."""
    index = root / "index.txt"
    if generated_resource(root):
        print(f"index     : {index} (packaged resource, kept)")
        return index
    return write_http_index(root)


def write_http_index(root: Path) -> Path:
    """Write the flat manifest consumed by the cart's HTTP filesystem."""
    entries = []
    for path in sorted(root.iterdir(), key=lambda item: item.name.lower()):
        if not path.is_file() or path.name in ("index.txt", "index.html"):
            continue
        if path.name.startswith(".") or not _package_resource.valid_remote_name(path.name):
            continue  # dotfiles, spaces and '=' cannot travel in the listing
        entries.append(f"type=file name={path.name} size={path.stat().st_size}")

    index = root / "index.txt"
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="ascii",
        prefix=".spxn-index-",
        dir=str(root),
        delete=False,
    ) as stream:
        temporary = Path(stream.name)
        stream.write("\n".join(entries) + "\n")
    try:
        temporary.replace(index)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
    return index


def safe_deploy_name(value: str) -> str:
    """Accept one portable filename, never a path outside a served root."""
    posix = PurePosixPath(value)
    windows = PureWindowsPath(value)
    if (
        not value
        or value in (".", "..")
        or posix.is_absolute()
        or windows.is_absolute()
        or windows.drive
        or len(posix.parts) != 1
        or len(windows.parts) != 1
    ):
        raise RuntimeError(f"deployment name must be a single filename: {value!r}")
    if not _package_resource.valid_remote_name(value):
        raise RuntimeError(
            f"deployment name cannot be listed by the HTTP filesystem: {value!r}"
        )
    return value


def copy_deployment(source: Path, root: Path, name: str) -> Path:
    """Atomically replace one file inside root without following a target link."""
    root.mkdir(parents=True, exist_ok=True)
    destination = root / name
    with tempfile.NamedTemporaryFile(
        prefix=".spxn-deploy-", dir=str(root), delete=False
    ) as stream:
        temporary = Path(stream.name)
    try:
        shutil.copy2(source, temporary)
        temporary.replace(destination)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
    return destination


def deploy(
    source_value: str,
    name: str,
    ramfs_value: Optional[str] = None,
    root_value: Optional[str] = None,
) -> None:
    source = Path(source_value).expanduser().resolve()
    if not source.is_file():
        raise RuntimeError(f"build does not exist: {source}")
    name = safe_deploy_name(name)
    root = resolve_root(root_value)
    destination = copy_deployment(source, root, name)
    if source.stat().st_size != destination.stat().st_size:
        raise RuntimeError(f"short copy to {destination}")
    index = refresh_http_index(root)
    print(f"deployed  : {destination} ({destination.stat().st_size} bytes)")
    print(f"index     : {index}")
    print(f"sha256   : {sha256(destination)}")
    print(f'Spectrum : %tapein "{name}"  then  LOAD ""')

    ramfs = find_ramfs(ramfs_value)
    if ramfs:
        fuse_destination = copy_deployment(source, ramfs, name)
        print(f"FuseX    : {fuse_destination} (xfs://ram/)")
    else:
        print("FuseX    : RAMFS not found; set FUSEX_RAMFS to enable that copy")


def serve_http(root_value: Optional[str], port: int, ip_value: Optional[str]) -> None:
    root = resolve_root(root_value)
    refresh_http_index(root)
    ip = lan_ip(ip_value)
    print(f"Serving {root} at http://{ip}:{port}/")
    print(f'%mount 3, "http://{ip}:{port}/"')
    print("%fs 3")
    print(firewall_hint(ip, port, "tcp"))
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(root)
    )
    server = http.server.ThreadingHTTPServer(("0.0.0.0", port), handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def serve_tnfs(
    root_value: Optional[str],
    port: int,
    ip_value: Optional[str],
    exe_value: Optional[str],
    slot: int = 3,
) -> None:
    root = resolve_root(root_value)
    binary = find_tnfsd(exe_value)
    if not binary:
        raise RuntimeError("tnfsd not found; run: tools/dev bootstrap-tnfs")
    ip = lan_ip(ip_value)
    print(f"Serving {root} over TNFS at {ip}:{port} (UDP)")
    print(f'%mount {slot}, "tnfs://{ip}/"')
    print(f"%fs {slot}")
    print(firewall_hint(ip, port, "udp"))
    subprocess.run([str(binary), str(root), "-p", str(port)], check=True)


def run_build(
    test_only: bool = False,
    collector: Optional[str] = None,
    listen_port: int = 2000,
) -> None:
    target = ["test"] if test_only else ["proof"]
    variables = []
    if not test_only:
        if not 1 <= listen_port <= 65535:
            raise RuntimeError("listen port must be between 1 and 65535")
        variables.append(f"COLLECTOR={lan_ip(collector)}")
        variables.append(f"PROOF_LISTEN_PORT={listen_port}")
    subprocess.run(
        ["make", "-C", str(DRIVER), MAKE_PYTHON, *variables, *target], check=True
    )


def run_accept_build(collector: Optional[str] = None) -> None:
    subprocess.run(
        [
            "make",
            "-C",
            str(DRIVER),
            MAKE_PYTHON,
            f"COLLECTOR={lan_ip(collector)}",
            "accept-proof",
        ],
        check=True,
    )


def run_accept_data_build(collector: Optional[str] = None) -> None:
    subprocess.run(
        [
            "make",
            "-C",
            str(DRIVER),
            MAKE_PYTHON,
            f"COLLECTOR={lan_ip(collector)}",
            "accept-data-proof",
        ],
        check=True,
    )


def launch_fusex(
    tap_value: Optional[str], machine: str, gdb_port: int, exe_value: Optional[str]
) -> None:
    binary = require_fusex(exe_value)
    environment = None
    profile = None
    if host_system() == "win":
        profile = prepare_fusex_profile(binary)
        environment = os.environ.copy()
        environment["USERPROFILE"] = str(profile)
    argv = [
        str(binary),
        "--machine",
        machine,
        "--speed",
        "100",
        "--spectranet",
        "--gdbserver-enable",
        "--gdbserver-port",
        str(gdb_port),
    ]
    if tap_value:
        tap = Path(tap_value).expanduser().resolve()
        if not tap.is_file():
            raise RuntimeError(f"TAP does not exist: {tap}")
        argv.append(str(tap))
    print(f"FuseX     : {binary}")
    print(f"machine   : {machine}")
    print(f"gdbserver : {gdb_port}")
    if profile:
        print(f"profile   : {profile} (Launcher/menu, autoboot disabled)")
    ramfs = profile / "xfs" if profile else find_ramfs()
    print(f"RAMFS     : {ramfs or 'not detected (set FUSEX_RAMFS)'}")
    subprocess.Popen(argv, env=environment)


def run_fusex_test(
    tap_value: str,
    timeout: int,
    expected: list[str],
    rejected: list[str],
    machine: str,
    exe_value: Optional[str],
    next_boot: Optional[list[str]] = None,
) -> None:
    if timeout < 1:
        raise RuntimeError("FuseX test timeout must be at least one second")
    if host_system() != "win":
        raise RuntimeError(
            "FuseX test harness currently requires Windows; the private "
            "profile/TAP bootstrap is not verified on this host"
        )
    binary = require_fusex(exe_value)
    tap = Path(tap_value).expanduser().resolve()
    if not tap.is_file():
        raise RuntimeError(f"TAP does not exist: {tap}")

    argv = [
        str(binary),
        "--machine",
        machine,
        "--spectranet",
        "--traps",
        "--no-sound",
        "--speed",
        "100",
    ]
    with tempfile.TemporaryDirectory(prefix="spxn-fusex-test-") as temp_dir:
        profile = prepare_fusex_profile(binary, Path(temp_dir), tap)
        environment = os.environ.copy()
        environment["USERPROFILE"] = str(profile)
        print(f"FuseX test: {tap}")
        print("mode      : unattended TAP/stdout; no UI interaction")
        for index, wanted in enumerate([expected] + [[s] for s in next_boot or []], 1):
            if next_boot:
                print(f"FuseX boot {index}/{len(next_boot) + 1}", flush=True)
            _fusex_boot(argv, environment, timeout, wanted, rejected)


def _fusex_boot(
    argv: list[str], environment: dict[str, str], timeout: int,
    expected: list[str], rejected: list[str],
) -> None:
    process = subprocess.Popen(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=environment,
    )
    timed_out = False
    try:
        output, error_output = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        process.kill()
        output, error_output = process.communicate()

    output = output or ""
    error_output = error_output or ""
    if output:
        print(output.rstrip())
    if error_output:
        print("--- FuseX stderr ---")
        print(error_output.rstrip())
    found_rejections = [text for text in rejected if text in output]
    missing_expectations = [text for text in expected if text not in output]
    if found_rejections:
        raise RuntimeError(
            "FuseX test emitted rejected text: " + ", ".join(found_rejections)
        )
    if missing_expectations:
        raise RuntimeError(
            "FuseX test did not emit expected text: " + ", ".join(missing_expectations)
        )
    if not timed_out and process.returncode:
        raise RuntimeError(f"FuseX exited with code {process.returncode}")
    if timed_out:
        print("PASS FuseX stdout verdict (resident TAP stopped after verdict)")
    else:
        print("PASS FuseX stdout verdict")


def run_proof_collector(timeout: int) -> None:
    ip = lan_ip()
    print(firewall_hint(ip, 2000, "tcp"), flush=True)
    print(firewall_hint(ip, 2001, "tcp"), flush=True)
    subprocess.run(
        [
            sys.executable,
            str(TOOLS / "proof_collector.py"),
            "--port",
            "2000",
            "--timeout",
            str(timeout),
        ],
        check=True,
    )


def run_accept_collector(timeout: int) -> None:
    ip = lan_ip()
    print(firewall_hint(ip, 2000, "tcp"), flush=True)
    subprocess.run(
        [
            sys.executable,
            str(TOOLS / "accept_collector.py"),
            "--port",
            "2000",
            "--announce-timeout",
            str(timeout),
        ],
        check=True,
    )


def run_accept_data_collector(timeout: int) -> None:
    ip = lan_ip()
    print(firewall_hint(ip, 2000, "tcp"), flush=True)
    subprocess.run(
        [
            sys.executable,
            str(TOOLS / "accept_data_collector.py"),
            "--port",
            "2000",
            "--announce-timeout",
            str(timeout),
        ],
        check=True,
    )


def run_tnfs_probe(host: str, port: int) -> None:
    subprocess.run(
        [sys.executable, str(TOOLS / "tnfs_probe.py"), host, str(port)],
        check=True,
    )


def build_installer_resource(
    manifest: str,
    output: str,
    zx0: str,
    assembler: str,
    preview: Optional[str],
    force_install: bool = False,
) -> None:
    from build_installer import build

    written = build(
        Path(manifest),
        Path(output),
        zx0=zx0,
        assembler=assembler,
        preview=Path(preview) if preview else None,
        force_install=force_install,
    )
    for path in written:
        print(f"{path.name}: {path.stat().st_size} bytes")


def require_clean_port_authority() -> str:
    """Bind consumer work to a committed, read-only SpectraNext checkout."""
    return _port_pipeline.authority_commit(require_clean=True)


def direct_build(manifest: str, output: str, preview: Optional[str]) -> None:
    """Stage and verify the direct HTTP(S) resource; serve it with `dev http`."""
    try:
        from tools import direct_resource
    except ImportError:  # Direct execution from tools/.
        import direct_resource  # type: ignore[no-redef]

    manifest_path = Path(manifest).resolve()
    output_path = Path(output).resolve()
    written = direct_resource.build(
        manifest_path, output_path,
        preview=Path(preview).resolve() if preview else None,
    )
    direct_resource.verify(manifest_path, output_path)
    for path in written:
        print(f"{path.name}: {path.stat().st_size} bytes")
    print(f"resource  : {output_path}")
    print(f"serve     : tools/dev http --root {output_path} --port 8000")
    print('Spectrum  : %mount 3,"http://<host>:8000/"  then  %fs 3  then  %load "boot.zx"')


def port_request(manifest: str) -> None:
    """Route a consumer port request without creating consumer state."""
    consumer = Path.cwd().resolve()
    result = subprocess.run(
        ("git", "rev-parse", "--show-toplevel"),
        cwd=consumer,
        capture_output=True,
        text=True,
        errors="replace",
        check=True,
    )
    git_root = Path(result.stdout.strip()).resolve()
    if git_root != consumer:
        raise RuntimeError(f"run from the consumer repository root: {git_root}")
    if consumer == ROOT:
        raise RuntimeError("a consumer port request may not run from SpectraNext")
    authority = require_clean_port_authority()

    manifest_path = (consumer / manifest).resolve()
    if manifest_path != consumer and consumer not in manifest_path.parents:
        raise RuntimeError("port request manifest must stay inside the consumer")

    print(f"consumer  : {consumer}")
    print(f"authority : {authority} (read-only)")
    print("platform  : compatible generic repairs are pre-authorized; do not stop")
    print(f"contract  : {ROOT / 'docs' / 'porting.md'}")
    print(f"manifest  : {manifest_path}")
    if not manifest_path.is_file():
        print("state     : INTAKE")
        print(f"template  : {ROOT / 'docs' / 'port-manifest.example.json'}")
        print("next      : copy the template into the consumer, replace every intake")
        print("            placeholder, then rerun this request gate")
        return

    spec = _port_pipeline.load_manifest(manifest_path)
    if _port_pipeline._git(spec, "branch", "--show-current") == spec.repository["base"]:
        _port_pipeline.validate_local_checkout(spec)
        dev_entry = ROOT / "tools" / ("dev.cmd" if os.name == "nt" else "dev")
        relative_manifest = manifest_path.relative_to(consumer)
        print("state     : LOCAL_TEST_AVAILABLE (not a port handoff)")
        print("next      : test the integrated target without a branch or commit:")
        print(f"            {dev_entry} port local-test {relative_manifest} build/local-test.json")
        print("            For a new port, use the declared port branch/worktree instead.")
        return
    paths = _port_pipeline.validate_seam(spec)
    _port_pipeline.validate_resource_identity(spec)
    relative_manifest = manifest_path.relative_to(consumer)
    dev_entry = ROOT / "tools" / ("dev.cmd" if os.name == "nt" else "dev")
    print("state     : CHECKED")
    print(f"product   : {spec.product['name']}")
    print(f"branch    : {spec.repository['branch']}")
    print(f"changes   : {len(paths)} within declared seam")
    print("hardware  : " + ", ".join(_port_pipeline.required_hardware_cases(spec)))
    print("next      : implement only inside the declared seam; commit a clean")
    print("            candidate, then run:")
    print(f"            {dev_entry} port run {relative_manifest} build/port-gates.json")


def port_check(manifest: str) -> None:
    require_clean_port_authority()
    spec = _port_pipeline.load_manifest(Path(manifest))
    paths = _port_pipeline.validate_seam(spec)
    _port_pipeline.validate_resource_identity(spec)
    print(f"product   : {spec.product['name']}")
    print(f"branch    : {spec.repository['branch']}")
    print(f"changes   : {len(paths)} within declared seam")
    print("hardware  : " + ", ".join(_port_pipeline.required_hardware_cases(spec)))


def port_run(manifest: str, report: str, zx0: str, assembler: str) -> None:
    require_clean_port_authority()
    spec = _port_pipeline.load_manifest(Path(manifest))
    written: list[Path] = []
    run = _port_pipeline.run_gates(
        spec,
        build=lambda: written.extend(
            _port_pipeline.build_resource(spec, zx0=zx0, assembler=assembler)
        ),
    )
    for path in written:
        print(f"{path.name}: {path.stat().st_size} bytes")
    require_clean_port_authority()
    _port_pipeline.write_gate_report(spec, Path(report), run)
    print(f"gate report: {Path(report).resolve()}")


def port_hardware_template(manifest: str, gate_report: str, output: str) -> None:
    require_clean_port_authority()
    spec = _port_pipeline.load_manifest(Path(manifest))
    _port_pipeline.write_hardware_template(spec, Path(gate_report), Path(output))
    print(f"hardware checklist: {Path(output).resolve()}")
    install = _port_pipeline.resource_install(spec)
    print("resource install (local TNFS, Resource Index context):")
    print(f"  {install['serve']}")
    for command in install["spectrum"]:
        print(f"  {command}")
    print(f"  {install['warning']}")


def port_local_test(manifest: str, report: str, zx0: str, assembler: str) -> None:
    require_clean_port_authority()
    spec = _port_pipeline.load_manifest(Path(manifest))
    _port_pipeline.local_test(spec, Path(report), zx0=zx0, assembler=assembler)
    print(f"local test report (not a handoff): {Path(report).resolve()}")


def port_handoff(
    manifest: str, gate_report: str, hardware_report: str, output: str
) -> None:
    require_clean_port_authority()
    spec = _port_pipeline.load_manifest(Path(manifest))
    _port_pipeline.write_handoff(
        spec, Path(gate_report), Path(hardware_report), Path(output)
    )
    print(f"PASS handoff: {Path(output).resolve()}")


def doctor() -> int:
    print(f"platform  : {host_system()}-{host_arch()}")
    print(f"workspace : {ROOT}")
    print(f"python    : {platform.python_version()} ({sys.executable})")
    required = {name: executable((name,)) for name in ("make", "gcc", "zcc")}
    for name, path in required.items():
        print(f"{name:<10}: {path or 'MISSING'}")
    print(f"tnfsd     : {find_tnfsd() or 'missing (bootstrap-tnfs)'}")
    print(f"spx       : {executable(('spx',)) or 'optional, not installed'}")
    print(f"FuseX     : {find_fusex() or 'missing (bootstrap-fusex)'}")
    print(f"FuseX RAM : {find_ramfs() or 'missing (bootstrap-fusex)'}")
    try:
        print(f"LAN IPv4  : {lan_ip()}")
    except RuntimeError as error:
        print(f"LAN IPv4  : {error}")
    return 1 if any(path is None for path in required.values()) else 0


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__)
    commands = ap.add_subparsers(dest="command", required=True)

    commands.add_parser("doctor", help="inspect required and optional tools")
    ip = commands.add_parser("ip", help="print the selected LAN IPv4")
    ip.add_argument("--ip", help="validate and print this override")
    commands.add_parser("bootstrap-tnfs", help="install the native TNFS daemon")
    commands.add_parser(
        "bootstrap-fusex", help="install pinned FuseX into ignored repo tooling"
    )

    build = commands.add_parser("build", help="build the proof TAP")
    build.add_argument("--test-only", action="store_true")
    build.add_argument("--collector", help="collector IPv4; defaults to this host")
    build.add_argument("--listen-port", type=int, default=2000)

    installer = commands.add_parser(
        "installer", help="compile a reusable application installer resource"
    )
    installer.add_argument("manifest")
    installer.add_argument("output")
    installer.add_argument("--zx0", default="z88dk-zx0")
    installer.add_argument("--assembler", default="z88dk-z80asm")
    installer.add_argument("--preview")
    installer.add_argument(
        "--force-install",
        action="store_true",
        help="development only: reinstall even when local artifacts are current",
    )

    installer_template = commands.add_parser(
        "installer-template", help="generate the canonical installer SCR/PNG artwork"
    )
    installer_template.add_argument("output")
    installer_template.add_argument("--preview")
    installer_template.add_argument("--title", default="APPLICATION")
    installer_template.add_argument(
        "--placement", choices=("top", "bottom"), default="bottom"
    )

    direct = commands.add_parser(
        "direct",
        help="stage a direct HTTP(S) launch resource from the installer manifest",
    )
    direct.add_argument(
        "manifest", nargs="?", default="packaging/spectranext/installer.json"
    )
    direct.add_argument(
        "--output",
        default="build/spectranext-direct",
        help="new or empty resource directory (default: build/spectranext-direct)",
    )
    direct.add_argument("--preview", help="256x192 PNG of the loading screen")

    port = commands.add_parser(
        "port", help="run the fail-closed application porting pipeline"
    )
    port_commands = port.add_subparsers(dest="port_command", required=True)
    port_request_parser = port_commands.add_parser(
        "request", help="route a port request from the consumer repository"
    )
    port_request_parser.add_argument(
        "manifest", nargs="?", default="packaging/spectranext/port.json"
    )
    port_check_parser = port_commands.add_parser(
        "check", help="validate intake, checkout identity and the consumer seam"
    )
    port_check_parser.add_argument("manifest")
    port_run_parser = port_commands.add_parser(
        "run", help="run host/Classic/Spectranext gates and build the installer"
    )
    port_run_parser.add_argument("manifest")
    port_run_parser.add_argument("report")
    port_run_parser.add_argument("--zx0", default="z88dk-zx0")
    port_run_parser.add_argument("--assembler", default="z88dk-z80asm")
    port_local_parser = port_commands.add_parser(
        "local-test", help="test an integrated target without a port branch or commit; not a handoff"
    )
    port_local_parser.add_argument("manifest")
    port_local_parser.add_argument("report")
    port_local_parser.add_argument("--zx0", default="z88dk-zx0")
    port_local_parser.add_argument("--assembler", default="z88dk-z80asm")
    port_hw_parser = port_commands.add_parser(
        "hardware-template", help="create the exact hardware checklist"
    )
    port_hw_parser.add_argument("manifest")
    port_hw_parser.add_argument("gate_report")
    port_hw_parser.add_argument("output")
    port_handoff_parser = port_commands.add_parser(
        "handoff", help="emit a final PASS handoff from matching evidence"
    )
    port_handoff_parser.add_argument("manifest")
    port_handoff_parser.add_argument("gate_report")
    port_handoff_parser.add_argument("hardware_report")
    port_handoff_parser.add_argument("output")

    accept_build = commands.add_parser(
        "build-accept", help="build the unsafe one-shot ROM ACCEPT diagnostic"
    )
    accept_build.add_argument(
        "--collector", help="collector IPv4; defaults to this host"
    )
    accept_data_build = commands.add_parser(
        "build-accept-data", help="build the bounded accepted-fd Q/R proof"
    )
    accept_data_build.add_argument(
        "--collector", help="collector IPv4; defaults to this host"
    )

    copy = commands.add_parser("deploy", help="copy a build to the served folder")
    copy.add_argument("path")
    copy.add_argument("--name", default="app.tap")
    copy.add_argument("--ramfs")
    copy.add_argument("--root")

    http = commands.add_parser("http", help="serve builds over read-only HTTP")
    http.add_argument("--root")
    http.add_argument("--port", type=int, default=8000)
    http.add_argument("--ip")

    tnfs = commands.add_parser("tnfs", help="serve builds over read-write TNFS")
    tnfs.add_argument("--root")
    tnfs.add_argument("--port", type=int, default=16384)
    tnfs.add_argument("--ip")
    tnfs.add_argument("--exe")
    tnfs.add_argument(
        "--slot",
        type=int,
        choices=range(4),
        default=3,
        help="printed mount slot; installer resources require --slot 2",
    )

    probe = commands.add_parser("probe", help="verify TNFS read-write locally")
    probe.add_argument("host", nargs="?", default="127.0.0.1")
    probe.add_argument("--port", type=int, default=16384)

    fusex = commands.add_parser("fusex", help="launch FuseX when installed")
    fusex.add_argument("--tap")
    fusex.add_argument(
        "--machine", choices=("48", "128", "plus2", "plus2a", "plus3"), default="48"
    )
    fusex.add_argument("--gdb-port", type=int, default=1337)
    fusex.add_argument("--exe")

    fusex_test = commands.add_parser(
        "fusex-test", help="run one TAP through FuseX stdout without UI interaction"
    )
    fusex_test.add_argument("tap")
    fusex_test.add_argument("--timeout", type=int, default=30)
    fusex_test.add_argument("--expect", action="append")
    fusex_test.add_argument("--reject", action="append")
    fusex_test.add_argument("--next-boot", action="append", metavar="VERDICT",
                            help="restart with the same private XFS and require VERDICT (repeatable)")
    fusex_test.add_argument(
        "--machine", choices=("48", "128", "plus2", "plus2a", "plus3"), default="48"
    )
    fusex_test.add_argument("--exe")

    proof = commands.add_parser("proof", help="run the hardware proof collector")
    proof.add_argument("--timeout", type=int, default=300)
    accept = commands.add_parser(
        "accept-proof", help="run the one-shot ROM ACCEPT diagnostic peer"
    )
    accept.add_argument("--timeout", type=int, default=86400)
    accept_data = commands.add_parser(
        "accept-data-proof", help="run the bounded accepted-fd Q/R collector"
    )
    accept_data.add_argument("--timeout", type=int, default=86400)
    return ap


def main(argv: Optional[list[str]] = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "doctor":
            return doctor()
        if args.command == "ip":
            print(lan_ip(args.ip))
            return 0
        if args.command == "bootstrap-tnfs":
            install_tnfsd()
        elif args.command == "bootstrap-fusex":
            install_fusex()
        elif args.command == "build":
            run_build(args.test_only, args.collector, args.listen_port)
        elif args.command == "installer":
            build_installer_resource(
                args.manifest,
                args.output,
                args.zx0,
                args.assembler,
                args.preview,
                args.force_install,
            )
        elif args.command == "installer-template":
            from installer_screen_template import write_template

            output = Path(args.output).resolve()
            preview = Path(args.preview).resolve() if args.preview else None
            write_template(output, preview, args.title, args.placement)
            print(f"SCR       : {output} (6912 bytes)")
            if preview is not None:
                print(f"PNG       : {preview} (256x192)")
            print("artwork   : full 256x192 source; never modified on disk")
            print(f"overlay   : {args.placement}, centred, 64x16 px")
            print("style     : black PAPER, bright-white INK, condensed Ikkle font")
        elif args.command == "direct":
            direct_build(args.manifest, args.output, args.preview)
        elif args.command == "port":
            if args.port_command == "request":
                port_request(args.manifest)
            elif args.port_command == "check":
                port_check(args.manifest)
            elif args.port_command == "run":
                port_run(args.manifest, args.report, args.zx0, args.assembler)
            elif args.port_command == "local-test":
                port_local_test(args.manifest, args.report, args.zx0, args.assembler)
            elif args.port_command == "hardware-template":
                port_hardware_template(args.manifest, args.gate_report, args.output)
            elif args.port_command == "handoff":
                port_handoff(
                    args.manifest,
                    args.gate_report,
                    args.hardware_report,
                    args.output,
                )
        elif args.command == "build-accept":
            run_accept_build(args.collector)
        elif args.command == "build-accept-data":
            run_accept_data_build(args.collector)
        elif args.command == "deploy":
            deploy(args.path, args.name, args.ramfs, args.root)
        elif args.command == "http":
            serve_http(args.root, args.port, args.ip)
        elif args.command == "tnfs":
            serve_tnfs(args.root, args.port, args.ip, args.exe, args.slot)
        elif args.command == "probe":
            run_tnfs_probe(args.host, args.port)
        elif args.command == "fusex":
            launch_fusex(args.tap, args.machine, args.gdb_port, args.exe)
        elif args.command == "fusex-test":
            run_fusex_test(
                args.tap,
                args.timeout,
                args.expect or ["PASS"],
                args.reject or ["FAIL"],
                args.machine,
                args.exe,
                args.next_boot,
            )
        elif args.command == "proof":
            run_proof_collector(args.timeout)
        elif args.command == "accept-proof":
            run_accept_collector(args.timeout)
        elif args.command == "accept-data-proof":
            run_accept_data_collector(args.timeout)
        return 0
    except KeyboardInterrupt:
        print("\nstopped", file=sys.stderr)
        return 130
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
