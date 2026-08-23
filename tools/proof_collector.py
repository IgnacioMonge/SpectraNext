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
from dataclasses import dataclass
from pathlib import Path

from proof_dump import classify_dump

REGDUMP_SIZE = 44
REGDUMP_VERSION = 2
REGDUMP_POLLCON = 0x01
REGDUMP_ACCEPT_REFUSED = 0x02
REGDUMP_ALL_CHECKS_PASSED = 0x04
REPORT_A = "REPORT A COMPLETE"
REPORT_C = "REPORT C COMPLETE"
SUCCESS_DONE = "DONE all checks passed"


@dataclass
class ReportSession:
    lines: list[str]
    markers: set[str]
    announced_port: int | None
    success_done: bool
    complete: bool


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
    required = (
        REGDUMP_POLLCON | REGDUMP_ACCEPT_REFUSED | REGDUMP_ALL_CHECKS_PASSED
    )
    if flags & required != required:
        return False, (
            f"outcome flags {flags:02X} lack POLLCON/refusal/all-checks "
            f"(need {required:02X})"
        )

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
    deadline: float,
    dump_received: threading.Event,
    dump_valid: threading.Event,
) -> None:
    """Watch until a complete valid dump; never stop merely on network DONE."""
    last_raw: bytes | None = None
    while time.monotonic() < deadline and not dump_valid.is_set():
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


def connect_back(
    ip: str, port: int, deadline: float, initial_delay: float = 10.0
) -> None:
    """Hold a phase-B peer while the Spectrum snapshots registers."""
    # C announces only after every transient listener has been closed. Leave
    # enough time for that report connection to close and B to record PRE.
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        note("phase B: deadline expired before connecting back")
        return
    if initial_delay:
        time.sleep(min(initial_delay, remaining))

    attempt = 0
    while time.monotonic() < deadline:
        attempt += 1
        try:
            remaining = deadline - time.monotonic()
            with socket.create_connection((ip, port), timeout=min(5.0, remaining)) as sock:
                note(f"phase B: connected to {ip}:{port}")
                sock.sendall(b"PING\n")
                # Keep the peer live long enough for LIVE, without relying on
                # ACCEPT or CLOSE returning on the known firmware path.
                time.sleep(min(20.0, max(0.0, deadline - time.monotonic())))
                note("phase B: closing held diagnostic peer")
            return
        except OSError as exc:
            note(f"phase B: attempt {attempt} failed ({exc})")
            time.sleep(min(1.5, max(0.0, deadline - time.monotonic())))
    note("phase B: gave up connecting back")


def recv_before_deadline(conn: socket.socket, size: int, deadline: float) -> bytes:
    """Receive once without allowing socket activity to extend the run."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("collector deadline expired")
    conn.settimeout(min(30.0, remaining))
    try:
        return conn.recv(size)
    except socket.timeout as exc:
        raise TimeoutError("report receive deadline expired") from exc


def receive_report_session(conn: socket.socket, deadline: float) -> ReportSession:
    """Read and classify one outbound TAP report connection."""
    lines: list[str] = []
    markers: set[str] = set()
    announced_port: int | None = None
    success_done = False
    buf = b""
    complete = True

    while True:
        try:
            chunk = recv_before_deadline(conn, 256, deadline)
        except TimeoutError:
            complete = False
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
                markers.add(line)
            if line.startswith("LISTEN "):
                try:
                    announced_port = int(line.split()[1])
                except (IndexError, ValueError):
                    note(f"invalid LISTEN announcement: {line}")
            if line == SUCCESS_DONE:
                success_done = True

    return ReportSession(lines, markers, announced_port, success_done, complete)


def outbound_complete(sessions: list[ReportSession]) -> bool:
    """Require A and C markers from distinct complete report sessions."""
    a_sessions = [i for i, session in enumerate(sessions) if REPORT_A in session.markers]
    c_sessions = [i for i, session in enumerate(sessions) if REPORT_C in session.markers]
    return any(a != c for a in a_sessions for c in c_sessions)


def parse_peer(value: str) -> tuple[str, int]:
    """Parse HOST:PORT for the explicit FuseX diagnostic peer."""
    host, separator, port_text = value.rpartition(":")
    if not separator or not host:
        raise argparse.ArgumentTypeError("peer must be HOST:PORT")
    try:
        port = int(port_text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("peer port must be an integer") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("peer port must be between 1 and 65535")
    return host, port


def run(options: argparse.Namespace) -> int:
    lines: list[str] = []
    report_sessions: list[ReportSession] = []
    dump_received = threading.Event()
    dump_valid = threading.Event()
    diagnostic_peer = getattr(options, "peer", None)
    dump_path = getattr(options, "dump_path", None)
    if dump_path is None:
        dump_path = Path(__file__).resolve().parents[1] / "serve" / "spxn-regdump.bin"

    try:
        dump_path.unlink()
    except FileNotFoundError:
        pass

    deadline = time.monotonic() + options.timeout
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", options.port))
    srv.listen(4)
    srv.settimeout(1.0)
    note(f"listening on 0.0.0.0:{options.port}")
    threading.Thread(
        target=watch_register_dump,
        args=(dump_path, deadline, dump_received, dump_valid),
        daemon=True,
    ).start()

    network_done = False
    diagnostic_sessions = 0

    if diagnostic_peer is not None:
        peer_host, peer_port = diagnostic_peer
        note(
            "FuseX diagnostic mode: the peer will be armed after the two "
            f"outbound TAP sessions, then connect to {peer_host}:{peer_port}"
        )

    try:
        # Network DONE does not end this loop: the dump is written afterward
        # (or concurrently) through TNFS and is part of the verdict.
        while time.monotonic() < deadline:
            if diagnostic_peer is not None and dump_valid.is_set():
                break
            if (
                diagnostic_peer is None
                and dump_valid.is_set()
                and network_done
                and outbound_complete(report_sessions)
            ):
                break
            srv.settimeout(min(1.0, max(0.001, deadline - time.monotonic())))
            try:
                conn, addr = srv.accept()
            except socket.timeout:
                continue
            peer_ip = addr[0]
            note(f"connection from {addr[0]}:{addr[1]}")
            with conn:
                session = receive_report_session(conn, deadline)
            lines.extend(session.lines)
            if session.complete:
                report_sessions.append(session)
                if diagnostic_peer is not None:
                    diagnostic_sessions += 1
                    note(
                        f"FuseX diagnostic: complete outbound session "
                        f"{diagnostic_sessions}/2"
                    )
                    if diagnostic_sessions == 2:
                        peer_host, peer_port = diagnostic_peer
                        threading.Thread(
                            target=connect_back,
                            args=(peer_host, peer_port, deadline, 0.0),
                            daemon=True,
                        ).start()
                if REPORT_C in session.markers and session.success_done:
                    network_done = True
                # Only a complete C report may arm the inbound diagnostic.
                # This prevents an old/partial A report from connecting to a
                # transient re-listen socket that the TAP must close safely.
                if (
                    diagnostic_peer is None
                    and REPORT_C in session.markers
                    and session.announced_port is not None
                ):
                    threading.Thread(
                        target=connect_back,
                        args=(peer_ip, session.announced_port, deadline),
                        daemon=True,
                    ).start()
            else:
                note("connection timed out before report completion")
            note("connection closed")
    finally:
        srv.close()

    fails = [line for line in lines if line.startswith("FAIL")]
    passes = [line for line in lines if line.startswith("PASS")]
    if diagnostic_peer is not None:
        note(f"FuseX diagnostic summary: {len(passes)} network pass, {len(fails)} fail")
        if dump_valid.is_set() and not fails:
            note("FuseX diagnostic: PASS (emulator evidence, not binding hardware proof)")
            return 0
        if not lines and not dump_received.is_set():
            note("FuseX diagnostic: nothing received and no dump written")
            return 2
        note("FuseX diagnostic: FAIL")
        return 1

    reports_complete = outbound_complete(report_sessions)
    report_markers = {
        marker for session in report_sessions for marker in session.markers
    }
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
    parser.add_argument(
        "--peer",
        type=parse_peer,
        metavar="HOST:PORT",
        help=(
            "FuseX diagnostic mode: connect directly to the announced guest "
            "listener and judge the versioned dump without network reports"
        ),
    )
    return run(parser.parse_args())


if __name__ == "__main__":
    sys.exit(main())
