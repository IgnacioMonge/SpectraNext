"""Peer for the single unsafe Windows ROM ACCEPT diagnostic.

The Spectrum first connects out and sends ``ACCEPT 2000``. This process then
connects back and holds that peer for a full 60 seconds. A valid result file
can only be written after ROM ACCEPT returns. If none exists at 60 seconds,
the peer remains open until the Spectrum is reset or the operator interrupts
the collector, so host closure cannot manufacture a late CLOSE_WAIT return.
"""

from __future__ import annotations

import argparse
import select
import socket
import sys
import time
from pathlib import Path
from typing import Optional, Tuple

from accept_result import classify_accept_result


HOLD_SECONDS = 60.0
PREPARE_SECONDS = 10.0
RESULT_PATH = Path(__file__).resolve().parents[1] / "serve" / "spxn-accept.bin"


def note(text: str) -> None:
    stamp = time.strftime("%H:%M:%S")
    print(f"[{stamp}] {text}", flush=True)


def read_line(conn: socket.socket) -> str:
    raw = b""
    conn.settimeout(10.0)
    while b"\n" not in raw and len(raw) < 80:
        chunk = conn.recv(80 - len(raw))
        if not chunk:
            break
        raw += chunk
    return raw.split(b"\n", 1)[0].decode("ascii", errors="replace").strip()


def connect_back(ip: str, port: int) -> socket.socket:
    deadline = time.monotonic() + 30.0
    attempt = 0
    while time.monotonic() < deadline:
        attempt += 1
        try:
            peer = socket.create_connection((ip, port), timeout=2.0)
            peer.setblocking(False)
            note(f"live peer connected to {ip}:{port} (attempt {attempt})")
            return peer
        except OSError as error:
            note(f"connect attempt {attempt} refused ({error})")
            time.sleep(0.5)
    raise RuntimeError("Spectrum listener did not accept a TCP handshake")


def result_if_present() -> Optional[Tuple[str, str]]:
    try:
        raw = RESULT_PATH.read_bytes()
    except FileNotFoundError:
        return None
    return classify_accept_result(raw)


def remove_stale_result() -> None:
    try:
        # TNFS-created files can carry the Windows read-only attribute.
        RESULT_PATH.chmod(0o666)
        RESULT_PATH.unlink()
    except FileNotFoundError:
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=2000)
    ap.add_argument("--announce-timeout", type=int, default=300)
    args = ap.parse_args()

    remove_stale_result()

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("0.0.0.0", args.port))
        server.listen(1)
        server.settimeout(args.announce_timeout)
        note(f"waiting for diagnostic announcement on 0.0.0.0:{args.port}")
        conn, addr = server.accept()
        with conn:
            line = read_line(conn)
        note(f"announcement from {addr[0]}:{addr[1]}: {line!r}")
        if line != "ACCEPT 2000":
            note("invalid announcement")
            return 2

    note(f"waiting {PREPARE_SECONDS:.0f} seconds for listener PRE trace")
    time.sleep(PREPARE_SECONDS)
    prepared = result_if_present()
    if prepared is not None:
        status, diagnosis = prepared
        note(f"TRACE {status.upper()}: {diagnosis}")
        if status == "invalid":
            return 2

    peer = connect_back(addr[0], 2000)
    start = time.monotonic()
    observed: Optional[Tuple[str, str]] = prepared
    try:
        while time.monotonic() - start < HOLD_SECONDS:
            current = result_if_present()
            if current is not None:
                observed = current
            readable, _, _ = select.select([peer], [], [], 0.25)
            if readable:
                try:
                    data = peer.recv(1)
                except (ConnectionResetError, OSError):
                    data = b""
                if not data:
                    note("peer closed before the 60-second proof window completed")
                    return 2

        note("live peer held for 60 seconds")
        final_result = result_if_present()
        if final_result is not None:
            observed = final_result
        if observed is not None:
            status, diagnosis = observed
            if status == "success":
                note(f"ACCEPT RETURNED: PASS ({diagnosis})")
                return 0
            if status == "returned":
                note(f"ACCEPT RETURNED: ROM/FD RESULT NEEDS FIX ({diagnosis})")
                return 1
            if status == "invalid":
                note(f"INVALID RUN: {diagnosis}")
                return 2
            note(f"PRE TRACE STILL WAITING: {diagnosis}")

        note("NO RETURN TRACE AFTER 60 SECONDS: if the border is yellow, reset now")
        note("holding peer open; reset the Spectrum or press Ctrl-C")
        while True:
            readable, _, _ = select.select([peer], [], [], 1.0)
            if not readable:
                continue
            try:
                data = peer.recv(1)
            except (ConnectionResetError, OSError):
                data = b""
            if not data:
                note("peer ended after reset; ROM ACCEPT did not return in-window")
                return 2
    finally:
        peer.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nstopped", file=sys.stderr)
        raise SystemExit(130)
