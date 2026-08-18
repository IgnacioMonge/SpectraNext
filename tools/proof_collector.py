"""Peer and log collector for the driver's proof TAP.

The TAP has no console we can read on hardware, so it reports over the
network — which also exercises the driver that is being tested. Three
phases, one connection at a time, because the driver serves one:

  A  the Spectrum connects here, sends its early results, closes
  B  the Spectrum listens; we connect back to it and echo-test
  C  the Spectrum connects here again with the verdict

    python tools\\proof_collector.py [--port 2000]

Prints every line the Spectrum sends, and exits non-zero unless it saw
the final PASS/FAIL summary with no FAIL lines.
"""

import argparse
import socket
import sys
import threading
import time

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=2000)
ap.add_argument("--timeout", type=int, default=300, help="give up after N seconds")
args = ap.parse_args()

lines: list[str] = []
peer_ip: str | None = None
done = threading.Event()


def note(text: str) -> None:
    stamp = time.strftime("%H:%M:%S")
    print(f"[{stamp}] {text}", flush=True)


def connect_back(ip: str, port: int) -> None:
    """Phase B: the Spectrum is listening, so we are the client now."""
    time.sleep(1.0)
    for attempt in range(1, 6):
        try:
            with socket.create_connection((ip, port), timeout=5) as s:
                note(f"phase B: connected to {ip}:{port}")
                s.sendall(b"PING\n")
                data = s.recv(64)
                note(f"phase B: got {data!r}")
                # Close from this side so the Spectrum sees POLLHUP.
            return
        except OSError as exc:
            note(f"phase B: attempt {attempt} failed ({exc})")
            time.sleep(1.5)
    note("phase B: gave up connecting back")


srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("0.0.0.0", args.port))
srv.listen(4)
srv.settimeout(args.timeout)
note(f"listening on 0.0.0.0:{args.port}")

deadline = time.time() + args.timeout
try:
    while time.time() < deadline and not done.is_set():
        try:
            conn, addr = srv.accept()
        except socket.timeout:
            break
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

if not lines:
    note("nothing received")
    sys.exit(2)
sys.exit(1 if fails or not done.is_set() else 0)
