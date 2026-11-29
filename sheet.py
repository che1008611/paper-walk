"""Cut a 3x3 chroma-key walk sheet into normalized frames + a clean atlas."""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(r"D:\数据opencode\projects\paper-walk")
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else None
OUT = ROOT / "out"
OUT.mkdir(parents=True, exist_ok=True)

TH = 620          # target figure height in px
CANVAS = (640, 800)
BASELINE = 742    # y of the shoe soles on the canvas
CELL = 512        # atlas cell size

img = Image.open(SRC).convert("RGB")
W, H = img.size
print("SHEET", W, H)


def key_green(rgb):
    a = rgb.astype(np.float32)
    bg = a[2:10, 2:10].reshape(-1, 3).mean(axis=0)
    d = np.sqrt(((a - bg) ** 2).sum(axis=2))
    # grid dividers are dark green, not bright green: kill anything green-dominant
    gdom = a[..., 1] - np.maximum(a[..., 0], a[..., 2])
    gate = 1.0 - np.clip((gdom - 12.0) / 40.0, 0, 1)
    alpha = np.clip((d - 25.0) / 150.0, 0, 1) * gate
    # un-premultiply against the key colour: recovers the real edge colour and
    # drops the green halo the jpeg leaves on hair strands
    safe = np.maximum(alpha, 0.08)[..., None]
    fg = (a - bg * (1 - alpha[..., None])) / safe
    fg = np.clip(fg, 0, 255)
    # the sheet bakes a pale green rim into the silhouette; neutralise it hard
    r, g, b = fg[..., 0], fg[..., 1], fg[..., 2]
    fg[..., 1] = np.minimum(g, (r + b) * 0.5 + 6)
    out = np.dstack([fg.astype(np.uint8), (alpha * 255).astype(np.uint8)])
    out[alpha < 0.02] = 0
    return out, tuple(int(v) for v in bg)


cells = []
for row in range(3):
    for col in range(3):
        x0, x1 = round(col * W / 3), round((col + 1) * W / 3)
        y0, y1 = round(row * H / 3), round((row + 1) * H / 3)
        INSET = 9  # skip the grid dividers so they don't blow up the bbox
        crop = np.asarray(img.crop((x0 + INSET, y0 + INSET, x1 - INSET, y1 - INSET)))
        rgba, bg = key_green(crop)
        ys, xs = np.nonzero(rgba[..., 3] > 20)
        bb = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
        h, w = bb[3] - bb[1], bb[2] - bb[0]
        touch = dict(
            top=bb[1] <= 1, bottom=bb[3] >= crop.shape[0] - 1,
            left=bb[0] <= 1, right=bb[2] >= crop.shape[1] - 1)
        cells.append(dict(i=len(cells), rgba=rgba, bb=bb, h=h, w=w,
                          touch=touch, bg=bg, size=(x1 - x0, y1 - y0)))
        print(f"cell {len(cells)-1}  bbox={bb} h={h} w={w} touch={[k for k, v in touch.items() if v]} bg={bg}")

heights = [c["h"] for c in cells]
med = float(np.median(heights))
scale = TH / med
print("median height", med, "scale", round(scale, 4))

for c in cells:
    im = Image.fromarray(c["rgba"], "RGBA")
    x0, y0, x1, y1 = c["bb"]
    fig = im.crop((x0, y0, x1, y1))
    nw, nh = max(1, round(fig.width * scale)), max(1, round(fig.height * scale))
    fig = fig.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    px = (CANVAS[0] - nw) // 2
    py = BASELINE - nh
    canvas.alpha_composite(fig, (px, py))
    c["frame"] = canvas
    print(f"frame {c['i']}  {nw}x{nh}  at ({px},{py})  baseline_ok={py + nh == BASELINE}")

for c in cells:
    p = OUT / "sprite_frames" / f"walk_{c['i']:02d}.png"
    p.parent.mkdir(parents=True, exist_ok=True)
    c["frame"].save(p)

atlas = Image.new("RGBA", (CELL * 3, CELL * 3), (0, 0, 0, 0))
for c in cells:
    f = c["frame"]
    s = min(CELL / f.width, CELL / f.height) * 0.92
    n = f.resize((round(f.width * s), round(f.height * s)), Image.LANCZOS)
    cx = (c["i"] % 3) * CELL + (CELL - n.width) // 2
    cy = (c["i"] // 3) * CELL + (CELL - n.height) // 2
    atlas.alpha_composite(n, (cx, cy))
atlas.save(OUT / "sprite_sheet.png")

# preview over a flat backdrop so the transparency does not hide misalignment
bgp = Image.new("RGBA", (atlas.width, atlas.height), (26, 30, 36, 255))
bgp.alpha_composite(atlas)
bgp.convert("RGB").save(OUT / "sprite_sheet_preview.png")

json.dump([{k: v for k, v in c.items() if k not in ("rgba", "frame")} for c in cells],
          open(OUT / "sprite_meta.json", "w"), indent=1)
print("WROTE", OUT / "sprite_frames", OUT / "sprite_sheet.png", OUT / "sprite_sheet_preview.png")
