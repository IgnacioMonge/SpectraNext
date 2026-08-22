"""Peer and log collector for the driver's proof TAP.

The TAP has no console we can read on hardware, so it reports over the
network. Phase A and phase C are complete outbound report sessions; phase B
is the final listener/register diagnostic. ``DONE`` is only a network marker:
the collector must keep watching the TNFS dump after it arrives.
"""

from __future__ import annotations

import argparse
import socket
import stat
import sys
import threading
import time
from pathlib import Path

from proof_dump import classify_dump

REGDUMP_SIZE = 44
REGDUMP_VERSION = 1
REGDUMP_POLLCON = 0x01
REGDUMP_ACCEPT_REFUSED = 0x02
REPORT_A = "REPORT A COMPLETE"
REPORT_C = "REPORT C COMPLETE"
SUCCESS_DONE = "DONE all checks passed"


def note(text: str) -> None:
    stamp = time.strftime("%H:%M:%S")
    print(f"[{stamp}] {text}", flush=True)


def classify_register_dump(raw: bytes) -> tuple[bool, str]:
    """Validate the versioned snapshots and phase-B outcome flags."""
    if len(raw) != REGDUMP_SIZE:
        return False, f"invalid dump length {len(raw)} (expected {REGDUMP_SIZE})"
    if raw[42] != REGDUMP_VERSION:
        return False, f"unsupported dump version {raw[42]} (expected {REGDUMP_VERSION})"

    flags = raw[43]
    required = REGDUMP_POLLCON | REGDUMP_ACCEPT_REFUSED
    if flags & required != required:
        return False, f"phase-B flags {flags:02X} lack POLLCON/refusal (need {required:02X})"

    valid, diagnosis = classify_dump(raw[:42])
    if not valid:
        return False, diagnosis
    return True, f"{diagnosis}; phase-B flags {flags:02X}"


def _log_snapshots(raw: bytes) -> None:
    for label, base in (("PRE", 0), ("LIVE", 21)):
        for bank in range(4):
            off = base + bank * 4
            note(
                f"DUMP {label} S{bank} "
                f"MR{raw[off]:02X} CR{raw[off + 1]:02X} "
                f"IR{raw[off + 2]:02X} SR{raw[off + 3]:02X}"
            )
        fds = " ".join(f"{value:02X}" for value in raw[base + 16 : base + 21])
        note(f"DUMP {label} FDS {fds}")


def watch_register_dump(
    dump_path: Path,
    timeout: int,
    dump_received: threading.Event,
    dump_valid: threading.Event,
) -> None:
    """Watch until a complete valid dump; never stop merely on network DONE."""
    deadline = time.time() + timeout
    last_raw: bytes | None = None
    while time.time() < deadline and not dump_valid.is_set():
        try:
            raw = dump_path.read_bytes()
        except PermissionError:
            # The native TNFS daemon on Unix may materialize a file using the
            # ROM's mode byte literally (observed as 0005 on macOS). Restore
            # owner access so the host-side verdict can consume the dump.
            try:
                mode = dump_path.stat().st_mode
                dump_path.chmod(mode | stat.S_IRUSR | stat.S_IWUSR)
            except (FileNotFoundError, PermissionError):
                pass
            time.sleep(0.25)
            continue
        except FileNotFoundError:
            time.sleep(0.25)
            continue
        if len(raw) != REGDUMP_SIZE:
            time.sleep(0.25)
            continue
        if raw != last_raw:
            _log_snapshots(raw)
            valid, diagnosis = classify_register_dump(raw)
            note(f"register proof: {'PASS' if valid else 'FAIL'} ({diagnosis})")
            dump_received.set()
            last_raw = raw
            if valid:
                dump_valid.set()
                return
        time.sleep(0.25)


def connect_back(ip: str, port: int) -> None:
    """Hold a phase-B peer while the Spectrum snapshots registers."""
    # C announces only after every transient listener has been closed. Leave
    # enough time for that report connection to close and B to record PRE.
    time.sleep(10.0)
    for attempt in range(1, 6):
        try:
            with socket.create_connection((ip, port), timeout=5) as sock:
                note(f"phase B: connected to {ip}:{port}")
                sock.sendall(b"PING\n")
                # Keep the peer live long enough for LIVE, without relying on
                # ACCEPT or CLOSE returning on the known firmware path.
                time.sleep(20.0)
                note("phase B: closing held diagnostic peer")
            return
        except OSError as exc:
            note(f"phase B: attempt {attempt} failed ({exc})")
            time.sleep(1.5)
    note("phase B: gave up connecting back")


def run(options: argparse.Namespace) -> int:
    lines: list[str] = []
    report_markers: set[str] = set()
    report_sessions: list[set[str]] = []
    dump_received = threading.Event()
    dump_valid = threading.Event()
    dump_path = Path(__file__).resolve().parents[1] / "serve" / "spxn-regdump.bin"

    try:
        dump_path.unlink()
    except FileNotFoundError:
        pass

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", options.port))
    srv.listen(4)
    srv.settimeout(1.0)
    note(f"listening on 0.0.0.0:{options.port}")
    threading.Thread(
        target=watch_register_dump,
        args=(dump_path, options.timeout, dump_received, dump_valid),
        daemon=True,
    ).start()

    deadline = time.time() + options.timeout
    network_done = False

    def outbound_complete() -> bool:
        """Require A and C markers from distinct complete report sessions."""
        a_sessions = [i for i, markers in enumerate(report_sessions) if REPORT_A in markers]
        c_sessions = [i for i, markers in enumerate(report_sessions) if REPORT_C in markers]
        return any(a != c for a in a_sessions for c in c_sessions)

    try:
        # Network DONE does not end this loop: the dump is written afterward
        # (or concurrently) through TNFS and is part of the verdict.
        while time.time() < deadline:
            if dump_valid.is_set() and network_done and outbound_complete():
                break
            try:
                conn, addr = srv.accept()
            except socket.timeout:
                continue
            peer_ip = addr[0]
            note(f"connection from {addr[0]}:{addr[1]}")
            session_markers: set[str] = set()
            announced_port: int | None = None
            session_success_done = False
            buf = b""
            session_complete = True
            conn.settimeout(30)
            with conn:
                while True:
                    try:
                        chunk = conn.recv(256)
                    except socket.timeout:
                        session_complete = False
                        break
                    if not chunk:
                        break
                    buf += chunk
                    while b"\n" in buf:
                        raw_line, buf = buf.split(b"\n", 1)
                        line = raw_line.decode("latin-1").strip()
                        if not line:
                            continue
                        lines.append(line)
                        note(f"  {line}")
                        if line in (REPORT_A, REPORT_C):
                            session_markers.add(line)
                        if line.startswith("LISTEN "):
                            try:
                                announced_port = int(line.split()[1])
                            except (IndexError, ValueError):
                                note(f"invalid LISTEN announcement: {line}")
                        if line == SUCCESS_DONE:
                            # Validate it only after this complete session is
                            # known to be C; never stop dump watching here.
                            session_success_done = True
            if session_complete:
                report_sessions.append(session_markers)
                report_markers.update(session_markers)
                if REPORT_C in session_markers and session_success_done:
                    network_done = True
                # Only a complete C report may arm the inbound diagnostic.
                # This prevents an old/partial A report from connecting to a
                # transient re-listen socket that the TAP must close safely.
                if REPORT_C in session_markers and announced_port is not None:
                    threading.Thread(
                        target=connect_back,
                        args=(peer_ip, announced_port),
                        daemon=True,
                    ).start()
            else:
                note("connection timed out before report completion")
            note("connection closed")
    finally:
        srv.close()

    fails = [line for line in lines if line.startswith("FAIL")]
    passes = [line for line in lines if line.startswith("PASS")]
    reports_complete = outbound_complete()
    note(f"summary: {len(passes)} pass, {len(fails)} fail")
    for failure in fails:
        note(f"  {failure}")
    if not reports_complete:
        missing = sorted({REPORT_A, REPORT_C} - report_markers)
        note(f"missing complete outbound report marker(s): {', '.join(missing)}")
    if not network_done:
        note("missing network DONE marker")
    if not lines and not dump_received.is_set():
        note("nothing received")
        return 2
    return 0 if reports_complete and network_done and not fails and dump_valid.is_set() else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=2000)
    parser.add_argument("--timeout", type=int, default=300, help="give up after N seconds")
    return run(parser.parse_args())


if __name__ == "__main__":
    sys.exit(main())
