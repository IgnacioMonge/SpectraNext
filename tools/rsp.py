"""Minimal GDB remote-serial-protocol client for Spectranext diagnostics.

FuseX (--gdbserver-port, default 1337) and the cartridge's ESP32-C3 debugger
bridge both speak RSP over TCP. This client covers the two requests worth
having without a GDB build: console commands through ``qRcmd`` (for example
``controller-debug on`` to trace every mailbox operation, or ``metadata`` for
the OTA build tag) and memory reads through ``m``.

The debugger is unauthenticated on the LAN: use it only on a trusted network.
Delivery stays TNFS pull; this is a diagnostics tool only.

Usage:
    rsp.py HOST [--port 1337] monitor "controller-debug on"
    rsp.py HOST [--port 1337] read 0x5C00 16
"""

from __future__ import annotations

import argparse
import socket
import sys

# The firmware prints the Wi-Fi password in clear on wifi-connect.
REFUSED_MONITOR = ("wifi-connect",)


class RspError(RuntimeError):
    pass


def checksum(data: bytes) -> int:
    return sum(data) & 0xFF


def frame(data: bytes) -> bytes:
    return b"$" + data + b"#" + b"%02x" % checksum(data)


class RspClient:
    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.pending = b""

    @classmethod
    def connect(cls, host: str, port: int, timeout: float = 5.0) -> RspClient:
        return cls(socket.create_connection((host, port), timeout=timeout))

    def _byte(self) -> int:
        if not self.pending:
            self.pending = self.sock.recv(4096)
            if not self.pending:
                raise RspError("connection closed")
        value, self.pending = self.pending[0], self.pending[1:]
        return value

    def _packet(self) -> bytes:
        while self._byte() != ord("$"):
            pass  # acks and noise between packets
        body = bytearray()
        while (value := self._byte()) != ord("#"):
            body.append(value)
        sent = int(bytes((self._byte(), self._byte())), 16)
        if sent != checksum(bytes(body)):
            self.sock.sendall(b"-")
            raise RspError("bad packet checksum")
        self.sock.sendall(b"+")
        return bytes(body)

    def request(self, data: bytes) -> bytes:
        """Send one packet and return the final reply, skipping O output."""
        self.sock.sendall(frame(data))
        while True:
            reply = self._packet()
            if not (reply.startswith(b"O") and reply != b"OK"):
                return reply
            self.output.append(bytes.fromhex(reply[1:].decode("ascii")))

    def monitor(self, command: str) -> str:
        if command.split()[:1] and command.split()[0] in REFUSED_MONITOR:
            raise RspError(f"refused: {command.split()[0]} logs the password")
        self.output: list[bytes] = []
        reply = self.request(b"qRcmd," + command.encode("ascii").hex().encode())
        if reply.startswith(b"E"):
            raise RspError(f"monitor failed: {reply.decode('ascii')}")
        if reply not in (b"OK", b""):
            self.output.append(bytes.fromhex(reply.decode("ascii")))
        return b"".join(self.output).decode("latin-1")

    def read(self, address: int, length: int) -> bytes:
        self.output = []
        reply = self.request(b"m%x,%x" % (address, length))
        if reply.startswith(b"E") or len(reply) % 2:
            raise RspError(f"read failed: {reply.decode('ascii')}")
        return bytes.fromhex(reply.decode("ascii"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("host")
    parser.add_argument("--port", type=int, default=1337)
    sub = parser.add_subparsers(dest="action", required=True)
    mon = sub.add_parser("monitor", help="run one console command via qRcmd")
    mon.add_argument("command")
    rd = sub.add_parser("read", help="read memory via m")
    rd.add_argument("address", type=lambda v: int(v, 0))
    rd.add_argument("length", type=lambda v: int(v, 0))
    args = parser.parse_args(argv)
    client = RspClient.connect(args.host, args.port)
    try:
        if args.action == "monitor":
            sys.stdout.write(client.monitor(args.command))
        else:
            data = client.read(args.address, args.length)
            for offset in range(0, len(data), 16):
                row = data[offset : offset + 16]
                print(f"{args.address + offset:04X}: {row.hex(' ')}")
    except RspError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    finally:
        client.sock.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
