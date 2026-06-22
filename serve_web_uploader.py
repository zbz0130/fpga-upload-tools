#!/usr/bin/env python3
"""Serve the Web Serial image uploader on localhost."""

from __future__ import annotations

import argparse
import functools
import http.server
import pathlib
import socketserver


ROOT = pathlib.Path(__file__).resolve().parent / "web_uploader"


class NoCacheHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Serve the FPGA drag-and-drop uploader on localhost"
    )
    parser.add_argument("--host", default="127.0.0.1", help="bind host")
    parser.add_argument("--port", type=int, default=8000, help="bind port")
    args = parser.parse_args()

    handler = functools.partial(NoCacheHandler, directory=str(ROOT))
    with socketserver.TCPServer((args.host, args.port), handler) as httpd:
        url = f"http://{args.host}:{args.port}"
        print(f"Serving {ROOT}")
        print(f"Open {url} in Edge or Chrome.")
        print("Press Ctrl+C to stop.")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


if __name__ == "__main__":
    main()
