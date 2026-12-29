# SPDX-License-Identifier: MIT
"""Make a fixed diagnostic strip. Only pixels are carried by the test initramfs."""
from hashlib import sha256
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def render():
    fonts = {}
    for name, pin in [
        ("Bold","faa5f3656a78b2e2d450d27fe8382c778bc2b6bb5ea29c986664a6a435056ceb"),
        ("Regular","b76b0433203017ca80401b2ee0dd69350349871c4b19d504c34dbdd80541690a")
    ]:
        path = Path("/usr/share/fonts/opentype/noto") / ("NotoSansCJK-" + name + ".ttc")
        if sha256(path.read_bytes()).hexdigest() != pin:
            raise ValueError("font")
        fonts[name] = path
    bg, ink, muted, green = "#10141d", "#f4f6fe", "#aebdd0", "#88efd6"
    im = Image.new("RGB", (3200, 512), bg)
    draw = ImageDraw.Draw(im)
    def text(x, y, size, content, color, weight="Regular"):
        font = ImageFont.truetype(str(fonts[weight]), size, index=2)
        draw.text((x,y), content, font=font, anchor="lm", fill=color)
    draw.rounded_rectangle((310, 36, 2890, 476), 40, fill="#192332", outline="#303d50", width=2)
    draw.line((965,108,965,404), fill="#3a495e", width=3)
    text(451,205,153,"A  34",green,"Bold")
    text(460,355,49,"GKI   /   6.1.75",muted,"Bold")
    text(1090,153,85,"原厂内核已运行",ink,"Bold")
    text(1090,278,55,"两阶段均读到 A 槽，未访问 UFS 分区",green)
    text(1090,373,47,"未启动 HyperOS，检测结束后自动重启",muted)
    return im


if __name__ == "__main__":
    strip = render()
    strip.resize((1200,192), Image.Resampling.LANCZOS).save("preview.png")
    raw = strip.tobytes("raw","BGRX")
    with open("strip.bin","xb") as f:
        f.write(raw)
    print("pixels",len(raw),sha256(raw).hexdigest())
