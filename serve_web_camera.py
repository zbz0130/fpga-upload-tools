#!/usr/bin/env python3
"""Serve the webcam uploader and a mobile upload endpoint for FPGA frames."""

from __future__ import annotations

import argparse
import cgi
import functools
import http.server
import io
import json
import os
import pathlib
import socket
import socketserver
import struct
import threading
import time
from http import HTTPStatus

from PIL import Image
import serial


ROOT = pathlib.Path(__file__).resolve().parent / "web_camera_uploader"
MAGIC = b"IMG0"
TARGET_W = 800
TARGET_H = 600
IMG_BYTES = TARGET_W * TARGET_H * 2
DEFAULT_BAUD = 1_000_000
DEFAULT_CHUNK = 4096

SERVER_DEFAULT_PORT: str | None = None
SERVER_DEFAULT_BAUD = DEFAULT_BAUD
OCR_STATE_LOCK = threading.Lock()
OCR_STATE: dict[str, object] = {
    "text": "",
    "updated_at": 0.0,
    "source": "idle",
}
IPV6_ANY = "::"


def running_in_wsl() -> bool:
    try:
        release = pathlib.Path("/proc/sys/kernel/osrelease").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    release_lower = release.lower()
    return "microsoft" in release_lower or "wsl" in release_lower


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
        sockaddr = info[4]
        host = sockaddr[0]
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


def should_use_ipv6(host: str) -> bool:
    return ":" in host or host == IPV6_ANY


def rgb888_to_rgb565(r: int, g: int, b: int) -> int:
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)


def normalize_port(port_name: str) -> str:
    if os.name != "nt" and port_name.upper().startswith("COM") and port_name[3:].isdigit():
        return f"/dev/ttyS{int(port_name[3:])}"
    return port_name


def build_rgb565_payload(image_bytes: bytes) -> bytes:
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    src_w, src_h = img.size
    scale = min(TARGET_W / src_w, TARGET_H / src_h)
    new_w = max(1, int(round(src_w * scale)))
    new_h = max(1, int(round(src_h * scale)))
    img = img.resize((new_w, new_h), Image.BILINEAR)

    canvas = Image.new("RGB", (TARGET_W, TARGET_H), (0, 0, 0))
    off_x = (TARGET_W - new_w) // 2
    off_y = (TARGET_H - new_h) // 2
    canvas.paste(img, (off_x, off_y))

    px = canvas.load()
    payload = bytearray()
    for y in range(TARGET_H):
        for x in range(TARGET_W):
            r, g, b = px[x, y]
            value = rgb888_to_rgb565(r, g, b)
            payload.extend((value & 0xFF, (value >> 8) & 0xFF))
    return bytes(payload)


def update_ocr_state(text: str, source: str) -> None:
    with OCR_STATE_LOCK:
        OCR_STATE["text"] = text
        OCR_STATE["updated_at"] = time.time()
        OCR_STATE["source"] = source


def get_ocr_state() -> dict[str, object]:
    with OCR_STATE_LOCK:
        return dict(OCR_STATE)


def read_ocr_response(ser: serial.Serial, idle_timeout: float = 1.2, max_total_wait: float = 4.0) -> str:
    started = time.time()
    last_data_at = started
    chunks: list[bytes] = []

    while time.time() - started < max_total_wait:
        waiting = ser.in_waiting
        if waiting:
            chunks.append(ser.read(waiting))
            last_data_at = time.time()
            continue
        if chunks and time.time() - last_data_at >= idle_timeout:
            break
        time.sleep(0.05)

    if not chunks:
        return ""
    return b"".join(chunks).decode("utf-8", errors="replace").strip()


def send_payload_to_fpga(
    port_name: str,
    payload: bytes,
    baud: int = DEFAULT_BAUD,
    chunk: int = DEFAULT_CHUNK,
    read_ocr: bool = False,
) -> tuple[float, str]:
    if len(payload) != IMG_BYTES:
        raise ValueError(f"Unexpected payload size {len(payload)} bytes, expected {IMG_BYTES}.")

    header = MAGIC + struct.pack("<I", len(payload))
    normalized_port = normalize_port(port_name)
    start = time.time()

    with serial.Serial(normalized_port, baud, timeout=1) as ser:
        ser.reset_input_buffer()
        ser.reset_output_buffer()
        ser.write(header)
        view = memoryview(payload)
        sent = 0
        while sent < len(payload):
            written = ser.write(view[sent:sent + chunk])
            sent += written
        ser.flush()
        ocr_text = read_ocr_response(ser) if read_ocr else ""

    return time.time() - start, ocr_text


class NoCacheHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()

    def do_POST(self) -> None:
        if self.path != "/api/mobile-upload":
            self.send_error(HTTPStatus.NOT_FOUND, "Unknown API path")
            return

        ctype, pdict = cgi.parse_header(self.headers.get("Content-Type", ""))
        if ctype != "multipart/form-data":
            self.respond_json({"ok": False, "error": "Expected multipart/form-data upload."}, status=HTTPStatus.BAD_REQUEST)
            return

        form = cgi.FieldStorage(
            fp=self.rfile,
            headers=self.headers,
            environ={
                "REQUEST_METHOD": "POST",
                "CONTENT_TYPE": self.headers.get("Content-Type", ""),
            },
        )

        image_field = form["image"] if "image" in form else None
        if image_field is None or not getattr(image_field, "file", None):
            self.respond_json({"ok": False, "error": "Missing image file."}, status=HTTPStatus.BAD_REQUEST)
            return

        port_name = form.getfirst("serial_port", "").strip() or SERVER_DEFAULT_PORT
        if not port_name:
            self.respond_json({"ok": False, "error": "Missing serial port. Provide one in the form or start the server with --serial-port."}, status=HTTPStatus.BAD_REQUEST)
            return

        baud = int(form.getfirst("baud", str(SERVER_DEFAULT_BAUD)) or SERVER_DEFAULT_BAUD)
        filename = pathlib.Path(getattr(image_field, "filename", "upload")).name

        try:
            image_bytes = image_field.file.read()
            payload = build_rgb565_payload(image_bytes)
            update_ocr_state("等待 FPGA OCR 回传...", "mobile-upload")
            elapsed, ocr_text = send_payload_to_fpga(port_name, payload, baud=baud, read_ocr=True)
            if ocr_text:
                update_ocr_state(ocr_text, "mobile-upload")
            else:
                update_ocr_state("本次发送后未收到 OCR 回传。", "mobile-upload")
        except Exception as exc:  # noqa: BLE001
            update_ocr_state(f"OCR/串口处理失败: {exc}", "mobile-upload-error")
            self.respond_json({"ok": False, "error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        self.respond_json(
            {
                "ok": True,
                "file": filename,
                "serial_port": port_name,
                "baud": baud,
                "payload_bytes": len(payload),
                "elapsed_seconds": round(elapsed, 2),
                "ocr_text": ocr_text,
            }
        )

    def do_GET(self) -> None:
        if self.path == "/api/ocr-latest":
            state = get_ocr_state()
            self.respond_json(
                {
                    "ok": True,
                    "text": state["text"],
                    "updated_at": state["updated_at"],
                    "source": state["source"],
                }
            )
            return
        super().do_GET()

    def respond_json(self, payload: dict[str, object], status: HTTPStatus = HTTPStatus.OK) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class ThreadingHTTPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


class DualStackThreadingHTTPServer(ThreadingHTTPServer):
    address_family = socket.AF_INET6

    def server_bind(self) -> None:
        if hasattr(socket, "IPPROTO_IPV6") and hasattr(socket, "IPV6_V6ONLY"):
            try:
                self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            except OSError:
                pass
        super().server_bind()


def main() -> None:
    global SERVER_DEFAULT_PORT, SERVER_DEFAULT_BAUD

    parser = argparse.ArgumentParser(
        description="Serve the webcam uploader and mobile photo upload page for FPGA"
    )
    parser.add_argument("--host", default=IPV6_ANY, help="bind host, e.g. :: or 0.0.0.0")
    parser.add_argument("--port", type=int, default=3000, help="bind port")
    parser.add_argument("--serial-port", default="", help="default serial port, e.g. COM5")
    parser.add_argument("--baud", type=int, default=DEFAULT_BAUD, help="default UART baud rate")
    args = parser.parse_args()

    SERVER_DEFAULT_PORT = args.serial_port.strip() or None
    SERVER_DEFAULT_BAUD = args.baud

    handler = functools.partial(NoCacheHandler, directory=str(ROOT))
    server_cls = DualStackThreadingHTTPServer if should_use_ipv6(args.host) else ThreadingHTTPServer
    with server_cls((args.host, args.port), handler) as httpd:
        url = format_url(args.host, args.port)
        local_ip = guess_local_ip()
        local_ipv6_list = guess_ipv6_addresses()
        in_wsl = running_in_wsl()
        print(f"Serving {ROOT}")
        print(f"Open {url} in Edge or Chrome.")
        print(f"Mobile upload page: {format_url(args.host, args.port, '/mobile_upload.html')}")
        if args.host in {"0.0.0.0", IPV6_ANY} and local_ip and not in_wsl:
            print(f"LAN IPv4 desktop page: {format_url(local_ip, args.port)}")
            print(f"LAN IPv4 mobile upload page: {format_url(local_ip, args.port, '/mobile_upload.html')}")
        if args.host in {"0.0.0.0", IPV6_ANY} and local_ipv6_list and not in_wsl:
            print("LAN IPv6 desktop pages:")
            for ipv6 in local_ipv6_list:
                print(f"  {format_url(ipv6, args.port)}")
            print("LAN IPv6 mobile upload pages:")
            for ipv6 in local_ipv6_list:
                print(f"  {format_url(ipv6, args.port, '/mobile_upload.html')}")
        elif args.host in {"0.0.0.0", IPV6_ANY} and in_wsl:
            print("Detected WSL environment.")
            if local_ip:
                print(f"WSL IPv4 local address: {format_url(local_ip, args.port)}")
            for ipv6 in local_ipv6_list:
                print(f"WSL IPv6 local address: {format_url(ipv6, args.port)}")
            print("Note: phones on the hotspot usually cannot reach a service started inside WSL directly.")
            print("Recommended: start this script from Windows Python instead, then open the Windows hotspot IP on your phone.")
            print(r"Example on Windows IPv4: py tools\serve_web_camera.py --host 0.0.0.0")
            print(r"Example on Windows dual-stack: py tools\serve_web_camera.py --host ::")
        if SERVER_DEFAULT_PORT:
            print(f"Default serial port: {SERVER_DEFAULT_PORT} @ {SERVER_DEFAULT_BAUD}")
        print("Press Ctrl+C to stop.")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


if __name__ == "__main__":
    main()
