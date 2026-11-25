"""Loopback HTTP fixtures for the XFS mount and async latency proof TAPs."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from time import sleep


class ProofHandler(BaseHTTPRequestHandler):
    files = {
        "/": b"",
        "/MTS_MARK": b"REMOTE",
        "/delayed.json": b'{"answer":42}',
    }

    def reply(self, send_body):
        data = self.files.get(self.path)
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
    with ThreadingHTTPServer(("127.0.0.1", 18765), ProofHandler) as server:
        print("FuseX proof fixtures on http://127.0.0.1:18765/", flush=True)
        server.serve_forever()
