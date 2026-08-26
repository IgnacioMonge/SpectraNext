"""Health check for the TNFS server used by the hardware loop.

Mounts the root, lists it, writes a file and deletes it. Run it whenever
the Spectrum reports a mount error, to tell "server or firewall" apart
from "Spectrum side".

    tools/dev probe [host]

Header layout (tnfs-protocol.md): session id (2, LE), sequence, command.
Reply byte 4 is the status; 0 is success.
"""

import socket
import sys
from pathlib import Path

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 16384
TEST_NAME = "tnfs-write-test.txt"
TEST_BODY = b"spectranext write probe\n"

CMD_UMOUNT, CMD_MOUNT = 0x01, 0x00
CMD_OPENDIR, CMD_READDIR, CMD_CLOSEDIR = 0x10, 0x11, 0x12
CMD_WRITE, CMD_CLOSE, CMD_UNLINK, CMD_OPEN = 0x22, 0x23, 0x26, 0x29

O_WRONLY, O_CREAT, O_TRUNC = 0x0002, 0x0100, 0x0200

def check(reply, what):
    if reply[4] != 0:
        sys.exit(f"FAIL {what}: status 0x{reply[4]:02x}")
    return reply


def main() -> None:
    host = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_HOST
    port = int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_PORT
    sequence = 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(3)

        def send(sid, cmd, payload=b""):
            # Repeating a sequence byte makes the server replay its cached reply.
            nonlocal sequence
            sequence = (sequence + 1) & 0xFF
            request = sid.to_bytes(2, "little") + bytes([sequence, cmd]) + payload
            sock.sendto(request, (host, port))
            return sock.recvfrom(1024)[0]

        r = check(send(0x0000, CMD_MOUNT, b"\x01\x00/\x00\x00\x00"), "MOUNT")
        sid = int.from_bytes(r[0:2], "little")
        print(f"MOUNT    ok   session=0x{sid:04x} server={r[6]}.{r[5]}")

        r = check(send(sid, CMD_OPENDIR, b"/\x00"), "OPENDIR")
        handle = r[5]
        names = []
        while True:
            r = send(sid, CMD_READDIR, bytes([handle]))
            if r[4] != 0:
                break
            names.append(r[5:].split(b"\x00")[0].decode("latin-1"))
        send(sid, CMD_CLOSEDIR, bytes([handle]))
        print(f"READDIR  ok   {[n for n in names if n not in ('.', '..')]}")

        flags = (O_WRONLY | O_CREAT | O_TRUNC).to_bytes(2, "little")
        r = check(
            send(
                sid,
                CMD_OPEN,
                flags
                + (0o666).to_bytes(2, "little")
                + f"/{TEST_NAME}\x00".encode(),
            ),
            "OPEN",
        )
        fd = r[5]
        check(
            send(
                sid,
                CMD_WRITE,
                bytes([fd]) + len(TEST_BODY).to_bytes(2, "little") + TEST_BODY,
            ),
            "WRITE",
        )
        send(sid, CMD_CLOSE, bytes([fd]))
        print(f"WRITE    ok   /{TEST_NAME} ({len(TEST_BODY)} bytes)")

        served = Path(__file__).resolve().parent.parent / "serve" / TEST_NAME
        if served.exists():
            assert served.read_bytes() == TEST_BODY, f"content mismatch in {served}"
            print(f"VERIFY   ok   {served}")
        else:
            print(f"VERIFY   skip (root is not {served.parent})")

        check(send(sid, CMD_UNLINK, f"/{TEST_NAME}\x00".encode()), "UNLINK")
        send(sid, CMD_UMOUNT)
        print("OK: TNFS server is reachable, listable and writable")


if __name__ == "__main__":
    main()
