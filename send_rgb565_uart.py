#!/usr/bin/env python3
import argparse
import os
import struct
import sys
import time

import serial


MAGIC = b"IMG0"
IMG_BYTES = 800 * 600 * 2


def normalize_port(port_name: str) -> str:
    # Allow Windows-style COM names even when running from WSL/Linux.
    if os.name != "nt" and port_name.upper().startswith("COM") and port_name[3:].isdigit():
        return f"/dev/ttyS{int(port_name[3:])}"
    return port_name


def main():
    ap = argparse.ArgumentParser(description="Send RGB565 raw frame to FPGA over LAB_UART")
    ap.add_argument("port", help="serial port, e.g. COM5")
    ap.add_argument("input", help="input .bin file")
    ap.add_argument("--baud", type=int, default=1_000_000, help="UART baud rate")
    ap.add_argument("--chunk", type=int, default=4096, help="bytes per write")
    args = ap.parse_args()

    payload = open(args.input, "rb").read()
    if len(payload) != IMG_BYTES:
        raise SystemExit(
            f"Unexpected payload size: {len(payload)} bytes. "
            f"Expected {IMG_BYTES} bytes for 800x600 RGB565."
        )
    header = MAGIC + struct.pack("<I", len(payload))
    total = len(header) + len(payload)
    port_name = normalize_port(args.port)

    try:
        ser = serial.Serial(port_name, args.baud, timeout=1)
    except serial.SerialException as exc:
        raise SystemExit(
            f"Could not open serial port '{port_name}'. "
            f"If you are in WSL, use the actual Windows port (for example COM11) "
            f"or its mapped Linux name (for example /dev/ttyS11). Details: {exc}"
        ) from exc

    with ser:
        ser.reset_input_buffer()
        ser.reset_output_buffer()
        sent = 0
        ser.write(header)
        sent += len(header)
        print(f"Sent header, payload length = {len(payload)} bytes")

        start = time.time()
        view = memoryview(payload)
        while sent < total:
            payload_sent = sent - len(header)
            chunk = view[payload_sent:payload_sent + args.chunk]
            written = ser.write(chunk)
            sent += written
            percent = sent * 100.0 / total
            sys.stdout.write(f"\rProgress: {percent:6.2f}%")
            sys.stdout.flush()
        ser.flush()
        elapsed = time.time() - start
        print(f"\nDone in {elapsed:.2f}s")


if __name__ == "__main__":
    main()
