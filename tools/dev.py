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
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Iterable, Optional


ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
SERVE = ROOT / "serve"
DRIVER = ROOT / "driver"
MAKE_PYTHON = f'PYTHON="{Path(sys.executable).resolve().as_posix()}"'
TNFSD_VERSION = "v24.0522.1"
TNFSD_RELEASE = "https://github.com/FujiNetWIFI/tnfsd/releases/download"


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
    candidates = []
    if configured:
        candidates.append(Path(configured).expanduser())
    found = executable(("fusex", "fuse"))
    if found:
        candidates.append(found)

    home = Path.home()
    if host_system() == "win":
        candidates.append(
            Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
            / "FuseX/fuse.exe"
        )
    elif host_system() == "macos":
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

    candidates = []
    if host_system() == "win" and os.environ.get("USERPROFILE"):
        candidates.append(Path(os.environ["USERPROFILE"]) / "xfs")
    candidates.extend(
        [
            Path.home() / "xfs",
            Path.home() / ".fuse" / "xfs",
            Path.home() / ".config" / "fuse" / "xfs",
            Path.home() / "Library/Application Support/Fuse/xfs",
        ]
    )
    return next((path.resolve() for path in candidates if path.is_dir()), None)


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


def resolve_root(value: Optional[str]) -> Path:
    root = Path(value).expanduser().resolve() if value else SERVE
    if not root.is_dir():
        raise RuntimeError(f"directory does not exist: {root}")
    return root


def write_http_index(root: Path) -> Path:
    """Write the flat manifest consumed by the cart's HTTP filesystem."""
    entries = []
    for path in sorted(root.iterdir(), key=lambda item: item.name.lower()):
        if path.is_file() and path.name != "index.txt":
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


def deploy(source_value: str, name: str, ramfs_value: Optional[str] = None) -> None:
    source = Path(source_value).expanduser().resolve()
    if not source.is_file():
        raise RuntimeError(f"build does not exist: {source}")
    name = safe_deploy_name(name)
    destination = copy_deployment(source, SERVE, name)
    if source.stat().st_size != destination.stat().st_size:
        raise RuntimeError(f"short copy to {destination}")
    index = write_http_index(SERVE)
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
    write_http_index(root)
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
) -> None:
    root = resolve_root(root_value)
    binary = find_tnfsd(exe_value)
    if not binary:
        raise RuntimeError("tnfsd not found; run: tools/dev bootstrap-tnfs")
    ip = lan_ip(ip_value)
    print(f"Serving {root} over TNFS at {ip}:{port} (UDP)")
    print(f'%mount 3, "tnfs://{ip}/"')
    print("%fs 3")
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
    binary = find_fusex(exe_value)
    if not binary:
        raise RuntimeError("FuseX not found; set FUSEX_EXE to its executable")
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
    ramfs = find_ramfs()
    print(f"RAMFS     : {ramfs or 'not detected (set FUSEX_RAMFS)'}")
    subprocess.Popen(argv)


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


def run_tnfs_probe(host: str) -> None:
    subprocess.run([sys.executable, str(TOOLS / "tnfs_probe.py"), host], check=True)


def build_installer_resource(
    manifest: str, output: str, zx0: str, assembler: str, preview: Optional[str]
) -> None:
    from build_installer import build

    written = build(
        Path(manifest),
        Path(output),
        zx0=zx0,
        assembler=assembler,
        preview=Path(preview) if preview else None,
    )
    for path in written:
        print(f"{path.name}: {path.stat().st_size} bytes")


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

    manifest_path = (consumer / manifest).resolve()
    if manifest_path != consumer and consumer not in manifest_path.parents:
        raise RuntimeError("port request manifest must stay inside the consumer")

    print(f"consumer  : {consumer}")
    print(f"authority : {ROOT / 'docs' / 'porting.md'}")
    print(f"manifest  : {manifest_path}")
    if not manifest_path.is_file():
        print("state     : INTAKE")
        print(f"template  : {ROOT / 'docs' / 'port-manifest.example.json'}")
        print("next      : copy the template into the consumer, replace every intake")
        print("            placeholder, then rerun this request gate")
        return

    from port_pipeline import load_manifest, required_hardware_cases, validate_seam

    spec = load_manifest(manifest_path)
    paths = validate_seam(spec)
    relative_manifest = manifest_path.relative_to(consumer)
    dev_entry = ROOT / "tools" / ("dev.cmd" if os.name == "nt" else "dev")
    print("state     : CHECKED")
    print(f"product   : {spec.product['name']}")
    print(f"branch    : {spec.repository['branch']}")
    print(f"changes   : {len(paths)} within declared seam")
    print("hardware  : " + ", ".join(required_hardware_cases(spec)))
    print("next      : implement only inside the declared seam; commit a clean")
    print("            candidate, then run:")
    print(f"            {dev_entry} port run {relative_manifest} build/port-gates.json")


def port_check(manifest: str) -> None:
    from port_pipeline import load_manifest, required_hardware_cases, validate_seam

    spec = load_manifest(Path(manifest))
    paths = validate_seam(spec)
    print(f"product   : {spec.product['name']}")
    print(f"branch    : {spec.repository['branch']}")
    print(f"changes   : {len(paths)} within declared seam")
    print("hardware  : " + ", ".join(required_hardware_cases(spec)))


def port_run(manifest: str, report: str, zx0: str, assembler: str) -> None:
    from port_pipeline import (
        build_resource,
        load_manifest,
        run_gates,
        write_gate_report,
    )

    spec = load_manifest(Path(manifest))
    commands = run_gates(spec)
    written = build_resource(spec, zx0=zx0, assembler=assembler)
    for path in written:
        print(f"{path.name}: {path.stat().st_size} bytes")
    write_gate_report(spec, Path(report), commands)
    print(f"gate report: {Path(report).resolve()}")


def port_hardware_template(manifest: str, gate_report: str, output: str) -> None:
    from port_pipeline import load_manifest, write_hardware_template

    spec = load_manifest(Path(manifest))
    write_hardware_template(spec, Path(gate_report), Path(output))
    print(f"hardware checklist: {Path(output).resolve()}")


def port_handoff(
    manifest: str, gate_report: str, hardware_report: str, output: str
) -> None:
    from port_pipeline import load_manifest, write_handoff

    spec = load_manifest(Path(manifest))
    write_handoff(spec, Path(gate_report), Path(hardware_report), Path(output))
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
    print(f"FuseX     : {find_fusex() or 'optional, not detected'}")
    print(f"FuseX RAM : {find_ramfs() or 'optional, not detected'}")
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

    http = commands.add_parser("http", help="serve builds over read-only HTTP")
    http.add_argument("--root")
    http.add_argument("--port", type=int, default=8000)
    http.add_argument("--ip")

    tnfs = commands.add_parser("tnfs", help="serve builds over read-write TNFS")
    tnfs.add_argument("--root")
    tnfs.add_argument("--port", type=int, default=16384)
    tnfs.add_argument("--ip")
    tnfs.add_argument("--exe")

    probe = commands.add_parser("probe", help="verify TNFS read-write locally")
    probe.add_argument("host", nargs="?", default="127.0.0.1")

    fusex = commands.add_parser("fusex", help="launch FuseX when installed")
    fusex.add_argument("--tap")
    fusex.add_argument(
        "--machine", choices=("48", "128", "plus2", "plus2a", "plus3"), default="48"
    )
    fusex.add_argument("--gdb-port", type=int, default=1337)
    fusex.add_argument("--exe")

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
        elif args.command == "build":
            run_build(args.test_only, args.collector, args.listen_port)
        elif args.command == "installer":
            build_installer_resource(
                args.manifest, args.output, args.zx0, args.assembler, args.preview
            )
        elif args.command == "port":
            if args.port_command == "request":
                port_request(args.manifest)
            elif args.port_command == "check":
                port_check(args.manifest)
            elif args.port_command == "run":
                port_run(args.manifest, args.report, args.zx0, args.assembler)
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
            deploy(args.path, args.name, args.ramfs)
        elif args.command == "http":
            serve_http(args.root, args.port, args.ip)
        elif args.command == "tnfs":
            serve_tnfs(args.root, args.port, args.ip, args.exe)
        elif args.command == "probe":
            run_tnfs_probe(args.host)
        elif args.command == "fusex":
            launch_fusex(args.tap, args.machine, args.gdb_port, args.exe)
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
