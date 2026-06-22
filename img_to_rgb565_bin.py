#!/usr/bin/env python3
#python tools/img_to_rgb565_bin.py your_input.jpg img800x600_rgb565.bin
#python tools/send_rgb565_uart.py COM5 img800x600_rgb565.bin

from PIL import Image
import argparse


def rgb888_to_rgb565(r, g, b):
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)


def main():
    ap = argparse.ArgumentParser(description="Convert image to 800x600 RGB565 little-endian raw bin")
    ap.add_argument("input", help="input image path")
    ap.add_argument("output", help="output .bin path")
    ap.add_argument("--width", type=int, default=800)
    ap.add_argument("--height", type=int, default=600)
    args = ap.parse_args()

    img = Image.open(args.input).convert("RGB")

    # Preserve aspect ratio, then center the scaled image on a black canvas.
    src_w, src_h = img.size
    scale = min(args.width / src_w, args.height / src_h)
    new_w = max(1, int(round(src_w * scale)))
    new_h = max(1, int(round(src_h * scale)))
    img = img.resize((new_w, new_h), Image.BILINEAR)

    canvas = Image.new("RGB", (args.width, args.height), (0, 0, 0))
    off_x = (args.width - new_w) // 2
    off_y = (args.height - new_h) // 2
    canvas.paste(img, (off_x, off_y))
    img = canvas
    px = img.load()

    with open(args.output, "wb") as f:
        for y in range(args.height):
            for x in range(args.width):
                r, g, b = px[x, y]
                v = rgb888_to_rgb565(r, g, b)
                # little-endian byte order for board SRAM tool
                f.write(bytes((v & 0xFF, (v >> 8) & 0xFF)))

    print(
        f"Wrote {args.output} ({args.width}x{args.height}, RGB565 LE), "
        f"content scaled to {new_w}x{new_h} with black padding"
    )


if __name__ == "__main__":
    main()
