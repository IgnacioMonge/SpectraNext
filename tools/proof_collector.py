"""Peer and log collector for the driver's proof TAP.

The TAP has no console we can read on hardware, so it reports over the
network — which also exercises the driver that is being tested. Two
phases, one connection at a time, because the driver serves one:

  A  the Spectrum connects here, sends its early results, closes
  B  the Spectrum listens; we hold one inbound connection while it snapshots
     the emulated W5100 registers and writes them to TNFS. It deliberately
     calls neither CLOSE nor ACCEPT on that inbound socket

    tools/dev proof

Prints every line the Spectrum sends and decodes the TNFS register dump.
It exits non-zero if an early FAIL arrived or the 42-byte dump never appears.
"""

from __future__ import annotations

import argparse
import socket
import sys
import threading
import time
from pathlib import Path

from proof_dump import classify_dump

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=2000)
ap.add_argument("--timeout", type=int, default=300, help="give up after N seconds")
args = ap.parse_args()

lines: list[str] = []
peer_ip: str | None = None
done = threading.Event()
dump_received = threading.Event()
dump_valid = threading.Event()
dump_path = Path(__file__).resolve().parents[1] / "serve" / "spxn-regdump.bin"


def note(text: str) -> None:
    stamp = time.strftime("%H:%M:%S")
    print(f"[{stamp}] {text}", flush=True)


def connect_back(ip: str, port: int) -> None:
    """Phase B: hold a live peer while the Spectrum snapshots registers."""
    # Leave enough time for the 48K target to close phase A, exercise the
    # refused-connect rollback, create the listener, and record PRE before the
    # inbound handshake changes any emulated register.
    time.sleep(10.0)
    for attempt in range(1, 6):
        try:
            with socket.create_connection((ip, port), timeout=5) as s:
                note(f"phase B: connected to {ip}:{port}")
                s.sendall(b"PING\n")
                # Keep the handshake and RX data live long enough for the
                # LIVE snapshot. No PONG is expected: ACCEPT is intentionally
                # never called by this diagnostic.
                time.sleep(20.0)
                note("phase B: closing held diagnostic peer")
            return
        except OSError as exc:
            note(f"phase B: attempt {attempt} failed ({exc})")
            time.sleep(1.5)
    note("phase B: gave up connecting back")


def watch_register_dump() -> None:
    """Read the two 21-byte snapshots written through the TNFS mount."""
    deadline = time.time() + args.timeout
    while time.time() < deadline and not done.is_set():
        try:
            raw = dump_path.read_bytes()
        except FileNotFoundError:
            time.sleep(0.25)
            continue
        if len(raw) < 42:
            time.sleep(0.25)
            continue

        raw = raw[:42]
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
        valid, diagnosis = classify_dump(raw)
        note(f"register proof: {'PASS' if valid else 'FAIL'} ({diagnosis})")
        dump_received.set()
        if valid:
            dump_valid.set()
        done.set()
        return


srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("0.0.0.0", args.port))
srv.listen(4)
srv.settimeout(1.0)
note(f"listening on 0.0.0.0:{args.port}")

try:
    dump_path.chmod(0o666)
    dump_path.unlink()
except FileNotFoundError:
    pass
threading.Thread(target=watch_register_dump, daemon=True).start()

deadline = time.time() + args.timeout
try:
    while time.time() < deadline and not done.is_set():
        try:
            conn, addr = srv.accept()
        except socket.timeout:
            continue
        peer_ip = addr[0]
        note(f"connection from {addr[0]}:{addr[1]}")
        buf = b""
        conn.settimeout(30)
        with conn:
            while True:
                try:
                    chunk = conn.recv(256)
                except socket.timeout:
                    break
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    raw, buf = buf.split(b"\n", 1)
                    line = raw.decode("latin-1").strip()
                    if not line:
                        continue
                    lines.append(line)
                    note(f"  {line}")

                    # The Spectrum announces its listening port; go be
                    # its peer for phase B.
                    if line.startswith("LISTEN "):
                        port = int(line.split()[1])
                        threading.Thread(
                            target=connect_back, args=(peer_ip, port), daemon=True
                        ).start()
                    if line.startswith("DONE"):
                        done.set()
        note("connection closed")
finally:
    srv.close()

fails = [l for l in lines if l.startswith("FAIL")]
passes = [l for l in lines if l.startswith("PASS")]
note(f"summary: {len(passes)} pass, {len(fails)} fail")
for f in fails:
    note(f"  {f}")

if not lines and not dump_received.is_set():
    note("nothing received")
    sys.exit(2)
sys.exit(1 if fails or not dump_valid.is_set() else 0)
