"""HTTP fixtures for the XFS mount, async latency and long OPEN proof TAPs."""

from argparse import ArgumentParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address
from pathlib import Path
from time import sleep

PORT = 18765


class ProofHandler(BaseHTTPRequestHandler):
    files = {
        "/": b"",
        "/MTS_MARK": b"REMOTE",
        "/delayed.json": b'{"answer":42}',
    }

    def reply(self, send_body):
        data = self.files.get(self.path)
        if self.path.startswith("/signed?"):
            # Report the path as received, so a lost or changed byte shows up.
            path = self.path.encode("latin-1")
            data = b"%05d %05d" % (len(path), sum(path) % 65536)
        if send_body and self.path == "/delayed.json":
            sleep(1)
        self.send_response(404 if data is None else 200)
        self.send_header("Content-Length", str(len(data or b"")))
        self.end_headers()
        if send_body and data:
            self.wfile.write(data)

    def do_HEAD(self):
        self.reply(False)

    def do_GET(self):
        self.reply(True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--bind", type=IPv4Address, default="127.0.0.1")
    parser.add_argument(
        "--write-header", type=Path, help="write the TAP endpoint and exit"
    )
    args = parser.parse_args()
    endpoint = f"{args.bind}:{PORT}"
    if args.write_header:
        header = f'#define SPX_PROOF_HTTP_HOST "{endpoint}"\n'
        if (
            not args.write_header.exists()
            or args.write_header.read_text(encoding="ascii") != header
        ):
            args.write_header.write_text(header, encoding="ascii")
    else:
        with ThreadingHTTPServer((str(args.bind), PORT), ProofHandler) as server:
            print(f"Proof fixtures on http://{endpoint}/", flush=True)
            server.serve_forever()
