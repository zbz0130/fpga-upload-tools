#!/usr/bin/env python3
"""Serve the FPGA web portal landing page on localhost."""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import pathlib
import socket
import socketserver
from http import HTTPStatus


ROOT = pathlib.Path(__file__).resolve().parent / "web_portal"


def guess_local_ip() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return None


def guess_ipv6_addresses() -> list[str]:
    seen: set[str] = set()
    addresses: list[str] = []
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET6, socket.SOCK_STREAM)
    except OSError:
        return addresses

    for info in infos:
        host = info[4][0]
        if not host or host == "::1":
            continue
        if "%" in host:
            host = host.split("%", 1)[0]
        if host.lower().startswith("fe80:"):
            continue
        if host in seen:
            continue
        seen.add(host)
        addresses.append(host)
    return addresses


def format_url(host: str, port: int, path: str = "/") -> str:
    normalized_path = path if path.startswith("/") else f"/{path}"
    if ":" in host and not host.startswith("["):
        return f"http://[{host}]:{port}{normalized_path}"
    return f"http://{host}:{port}{normalized_path}"


class NoCacheHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()

    def do_GET(self) -> None:
        if self.path == "/api/portal-targets":
            ipv4 = guess_local_ip()
            ipv6_list = guess_ipv6_addresses()
            payload = {
                "ok": True,
                "camera_dashboard": "http://localhost:3000/",
                "mobile_localhost": "http://localhost:3000/mobile_upload.html",
                "image_uploader": "http://localhost:8000/",
                "mobile_ipv4": format_url(ipv4, 3000, "/mobile_upload.html") if ipv4 else "",
                "mobile_ipv6_list": [format_url(ipv6, 3000, "/mobile_upload.html") for ipv6 in ipv6_list],
            }
            self.respond_json(payload)
            return
        super().do_GET()

    def respond_json(self, payload: dict[str, object], status: HTTPStatus = HTTPStatus.OK) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Serve the FPGA web portal landing page on localhost"
    )
    parser.add_argument("--host", default="127.0.0.1", help="bind host")
    parser.add_argument("--port", type=int, default=7000, help="bind port")
    args = parser.parse_args()

    handler = functools.partial(NoCacheHandler, directory=str(ROOT))
    with socketserver.TCPServer((args.host, args.port), handler) as httpd:
        url = f"http://{args.host}:{args.port}"
        ipv4 = guess_local_ip()
        ipv6_list = guess_ipv6_addresses()
        print(f"Serving {ROOT}")
        print(f"Open {url} in Edge or Chrome.")
        print("Portal links:")
        print("  Camera dashboard: http://localhost:3000/")
        print("  Mobile upload page: http://localhost:3000/mobile_upload.html")
        print("  Image uploader: http://localhost:8000/")
        if ipv4:
            print(f"  Mobile upload over IPv4: {format_url(ipv4, 3000, '/mobile_upload.html')}")
        for ipv6 in ipv6_list:
            print(f"  Mobile upload over IPv6: {format_url(ipv6, 3000, '/mobile_upload.html')}")
        print("Press Ctrl+C to stop.")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


if __name__ == "__main__":
    main()
