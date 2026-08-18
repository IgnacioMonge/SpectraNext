"""Collector for the bounded accepted-fd Q -> R hardware proof."""

from __future__ import annotations

import argparse
import socket
import sys
import time
from pathlib import Path
from typing import Optional, Tuple

from accept_data_result import classify_accept_data_result


ROOT = Path(__file__).resolve().parents[1]
RETURN_PATH = ROOT / "serve" / "spxn-accept-return.bin"
DATA_PATH = ROOT / "serve" / "spxn-accept-data.bin"
PREPARE_SECONDS = 3.0
REPLY_TIMEOUT = 20.0
RESULT_TIMEOUT = 10.0


def note(text: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)


def remove_stale_results() -> None:
    for path in (RETURN_PATH, DATA_PATH):
        try:
            path.chmod(0o666)
            path.unlink()
        except FileNotFoundError:
            pass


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
            note(f"peer connected to {ip}:{port} (attempt {attempt})")
            return peer
        except OSError as error:
            note(f"connect attempt {attempt} refused ({error})")
            time.sleep(0.5)
    raise RuntimeError("Spectrum listener did not accept a TCP handshake")


def result_if_present(path: Path) -> Optional[Tuple[str, str]]:
    try:
        return classify_accept_data_result(path.read_bytes())
    except FileNotFoundError:
        return None


def wait_result(path: Path, timeout: float) -> Optional[Tuple[str, str]]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = result_if_present(path)
        if result is not None:
            return result
        time.sleep(0.25)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=2000)
    ap.add_argument("--announce-timeout", type=int, default=86400)
    args = ap.parse_args()

    remove_stale_results()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("0.0.0.0", args.port))
        server.listen(1)
        server.settimeout(args.announce_timeout)
        note(f"waiting for ACCEPT-DATA announcement on 0.0.0.0:{args.port}")
        conn, addr = server.accept()
        with conn:
            line = read_line(conn)
        note(f"announcement from {addr[0]}:{addr[1]}: {line!r}")
        if line != "ACCEPT-DATA 2000":
            note("invalid announcement")
            return 2

    time.sleep(PREPARE_SECONDS)
    with connect_back(addr[0], 2000) as peer:
        peer.settimeout(REPLY_TIMEOUT)
        note("sending Q")
        peer.sendall(b"Q")
        reply = peer.recv(1)
        if reply != b"R":
            note(f"FAIL expected R, received {reply!r}")
            result = result_if_present(DATA_PATH)
            if result:
                note(f"TRACE {result[0].upper()}: {result[1]}")
            return 1
        note("received R")

    returned = wait_result(RETURN_PATH, RESULT_TIMEOUT)
    final = wait_result(DATA_PATH, RESULT_TIMEOUT)
    if returned is None or final is None:
        note("FAIL one or both result files were not persisted")
        return 1
    note(f"RETURN TRACE {returned[0].upper()}: {returned[1]}")
    note(f"DATA TRACE {final[0].upper()}: {final[1]}")
    if returned[0] != "accepted" or final[0] != "success":
        return 1
    note("ACCEPT DATA PATH: PASS (listener -> accepted fd -> Q/R)")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nstopped", file=sys.stderr)
        raise SystemExit(130)
    except (OSError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1)

