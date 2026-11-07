from __future__ import annotations

import importlib.util
import socket
import threading
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "rsp.py"
SPEC = importlib.util.spec_from_file_location("spxn_rsp", MODULE_PATH)
assert SPEC and SPEC.loader
rsp = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rsp)


def serve(sock: socket.socket, replies: dict[bytes, list[bytes]], seen: list) -> None:
    """Answer each request with its packets, acking like a GDB stub."""
    buffer = b""
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            return
        buffer += chunk
        while b"#" in buffer and buffer.index(b"#") + 2 < len(buffer):
            start = buffer.index(b"$")
            end = buffer.index(b"#")
            body = buffer[start + 1 : end]
            buffer = buffer[end + 3 :]
            seen.append(body)
            sock.sendall(b"+")
            for reply in replies.get(body, [b"E01"]):
                sock.sendall(rsp.frame(reply))
        buffer = buffer.lstrip(b"+-")


class RspTests(unittest.TestCase):
    def run_client(self, replies):
        left, right = socket.socketpair()
        seen: list[bytes] = []
        thread = threading.Thread(target=serve, args=(right, replies, seen))
        thread.start()
        client = rsp.RspClient(left)
        return client, left, right, thread, seen

    def finish(self, left, right, thread):
        left.close()
        thread.join(2)
        right.close()

    def test_frame_checksum(self) -> None:
        self.assertEqual(rsp.frame(b"m0,4"), b"$m0,4#fd")

    def test_monitor_collects_console_output(self) -> None:
        command = b"qRcmd," + b"metadata".hex().encode()
        out = b"build 1.4\n".hex().encode()
        client, left, right, thread, seen = self.run_client(
            {command: [b"O" + out, b"OK"]}
        )
        try:
            self.assertEqual(client.monitor("metadata"), "build 1.4\n")
            self.assertEqual(seen, [command])
        finally:
            self.finish(left, right, thread)

    def test_read_memory(self) -> None:
        client, left, right, thread, _ = self.run_client({b"m5c00,4": [b"deadbeef"]})
        try:
            self.assertEqual(client.read(0x5C00, 4), bytes.fromhex("deadbeef"))
        finally:
            self.finish(left, right, thread)

    def test_refuses_password_logging_command(self) -> None:
        client = rsp.RspClient(None)
        with self.assertRaises(rsp.RspError):
            client.monitor("wifi-connect home secret")


if __name__ == "__main__":
    unittest.main()
