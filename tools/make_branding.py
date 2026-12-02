"""Build the LDP branding assets the plugin installs on each controller.

    python tools/make_branding.py [logo.png]

Writes (commit them; the controller never runs this):
  assets/ldp-branding.css  - added to FPP's custom.css: our logo beside the
                             Falcon/FPP logos in the web UI header (embedded
                             as a data URI, so it works with no internet)
  assets/ldp-oled.xbm      - 128x40 1-bit logo for the PiCap OLED boot screen
  tools/ldp-oled-preview.png - the OLED image enlarged, to eyeball it

The default logo is E:\\Promos\\LDPlogo3D.png (transparent background).
"""
import base64
import io
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
SRC = sys.argv[1] if len(sys.argv) > 1 else r"E:\Promos\LDPlogo3D.png"

HEADER_H = 44          # CSS px in the FPP header (Falcon logo is 26px)
OLED_W, OLED_H = 128, 40   # FPP draws the cape image at y=20 on a 128x64 OLED


def cropped_logo():
    im = Image.open(SRC).convert("RGBA")
    return im.crop(im.getchannel("A").getbbox())


def header_css(logo):
    # 2x pixels for sharp rendering on high-DPI screens
    h = HEADER_H * 2
    w = round(logo.width * h / logo.height)
    small = logo.resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    small.save(buf, "PNG", optimize=True)
    uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    css_w = round(w / 2)
    # FPP's .headerLeft already stretches (flex: 1) up to the hostname block;
    # stretching .fppBrand too and giving the logo auto margins centres it in
    # the empty space right of the version / update icons.
    return f"""/* L Designs Plus logo in the header, right of the FPP version (fpp-ldp-remote-support) */
.fppBrand {{ flex: 1; }}
.fppBrand::after {{
  content: "L Designs Plus";
  flex: none;
  height: {HEADER_H}px;
  line-height: {HEADER_H}px;
  padding-left: {css_w + 10}px;
  margin: -8px auto;
  white-space: nowrap;
  color: #f3c34a;
  font-size: 1.35em;
  font-weight: 700;
  letter-spacing: 0.02em;
  background: url("{uri}") no-repeat left center / {css_w}px {HEADER_H}px;
}}
""", len(buf.getvalue())


def font(size):
    for name in ("arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def oled(logo):
    img = Image.new("1", (OLED_W, OLED_H), 0)
    # Just the flame + L (the "Designs+" script below it is mush at 40px; the
    # text beside it carries the name). Silhouette from alpha, with the flame
    # (orange) separated from the L (gold) by a 1px dark gap so both read.
    mark = logo.crop((0, 0, logo.width, round(logo.height * 0.84)))
    lh = OLED_H
    lw = round(mark.width * lh / mark.height)
    small = mark.resize((lw, lh), Image.LANCZOS)
    px = small.load()
    solid = [[px[x, y][3] > 110 for x in range(lw)] for y in range(lh)]
    flame = [[solid[y][x] and px[x, y][0] - px[x, y][1] > 70 for x in range(lw)] for y in range(lh)]
    out = img.load()
    for y in range(lh):
        for x in range(lw):
            if not solid[y][x]:
                continue
            if flame[y][x]:
                near_l = any(0 <= y + dy < lh and 0 <= x + dx < lw and solid[y + dy][x + dx]
                             and not flame[y + dy][x + dx]
                             for dy in (-1, 0, 1) for dx in (-1, 0, 1))
                if near_l:
                    continue
            out[x + 2, y] = 1
    d = ImageDraw.Draw(img)
    x = lw + 8
    d.text((x, 1), "L Designs", font=font(15), fill=1)
    d.text((x, 20), "Plus", font=font(15), fill=1)
    return img


def write_xbm(img, path):
    # standard XBM: LSB-first bytes, 1 = ink (dark). FPP's reader inverts and
    # bit-reverses each byte, so lit OLED pixels must be written as 0.
    w, h = img.size
    px = img.load()
    out = []
    for y in range(h):
        for bx in range(0, w, 8):
            b = 0
            for i in range(8):
                if bx + i < w and not px[bx + i, y]:
                    b |= 1 << i
            out.append(b)
    lines = [", ".join(f"0x{b:02x}" for b in out[i:i + 12]) for i in range(0, len(out), 12)]
    with open(path, "w", newline="\n") as f:
        f.write(f"#define ldp_width {w}\n#define ldp_height {h}\n")
        f.write("static unsigned char ldp_bits[] = {\n   " + ",\n   ".join(lines) + " };\n")


def main():
    os.makedirs(ASSETS, exist_ok=True)
    logo = cropped_logo()
    css, png_bytes = header_css(logo)
    with open(os.path.join(ASSETS, "ldp-branding.css"), "w", newline="\n") as f:
        f.write(css)
    img = oled(logo)
    write_xbm(img, os.path.join(ASSETS, "ldp-oled.xbm"))
    # preview: OLED white-on-black, 4x
    prev = img.convert("L").resize((OLED_W * 4, OLED_H * 4), Image.NEAREST)
    prev.save(os.path.join(ROOT, "tools", "ldp-oled-preview.png"))
    print(f"header logo {png_bytes} bytes; css {len(css)} bytes; oled {OLED_W}x{OLED_H}")


if __name__ == "__main__":
    main()
