"""Expose the offline container's extraction endpoints on its private socket."""

import argparse
import http.client
import json
import os
import socketserver
from http.server import BaseHTTPRequestHandler
from pathlib import Path

MAX_BODY = 13 * 1024 * 1024
MAX_RESPONSE = 128_000


class Relay(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        if self.path != "/api/tags":
            self.send_error(404)
            return
        self.forward(None)

    def do_POST(self) -> None:
        if self.path != "/api/chat":
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= MAX_BODY:
                self.send_error(413)
                return
            data = self.rfile.read(size)
            value = json.loads(data)
        except (OSError, ValueError):
            self.send_error(400)
            return
        if (
            not isinstance(value, dict)
            or "tools" in value
            or value.get("stream") is not False
        ):
            self.send_error(400)
            return
        self.forward(data)

    def forward(self, body: bytes | None) -> None:
        upstream = http.client.HTTPConnection("127.0.0.1", 11434, timeout=235)
        try:
            upstream.request(
                self.command, self.path, body, {"Content-Type": "application/json"}
            )
            response = upstream.getresponse()
            output = response.read(MAX_RESPONSE + 1)
            if response.status != 200 or len(output) > MAX_RESPONSE:
                self.send_error(502)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(output)))
            self.end_headers()
            self.wfile.write(output)
        except (OSError, http.client.HTTPException):
            self.close_connection = True
        finally:
            upstream.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("socket", type=Path)
    args = parser.parse_args()
    if not args.socket.is_absolute():
        parser.error("The Unix socket path must be absolute.")
    os.umask(0o077)
    with socketserver.UnixStreamServer(str(args.socket), Relay) as server:
        try:
            server.serve_forever()
        finally:
            args.socket.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
