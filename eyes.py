"""Cut the 3x3 eye-direction sheet into nine aligned bust frames."""

import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(r"D:\数据opencode\projects\paper-walk")
SRC = ROOT / "in" / "eye_src.jpg"
OUT = ROOT / "out" / "eye_frames"
OUT.mkdir(parents=True, exist_ok=True)
INSET = 9

img = Image.open(SRC).convert("RGB")
W, H = img.size


def key_green(rgb):
    a = rgb.astype(np.float32)
    bg = a[2:10, 2:10].reshape(-1, 3).mean(axis=0)
    d = np.sqrt(((a - bg) ** 2).sum(axis=2))
    gdom = a[..., 1] - np.maximum(a[..., 0], a[..., 2])
    gate = 1.0 - np.clip((gdom - 12.0) / 40.0, 0, 1)
    alpha = np.clip((d - 25.0) / 150.0, 0, 1) * gate
    safe = np.maximum(alpha, 0.08)[..., None]
    fg = np.clip((a - bg * (1 - alpha[..., None])) / safe, 0, 255)
    r, g, b = fg[..., 0], fg[..., 1], fg[..., 2]
    fg[..., 1] = np.minimum(g, (r + b) * 0.5 + 6)
    out = np.dstack([fg.astype(np.uint8), (alpha * 255).astype(np.uint8)])
    out[alpha < 0.02] = 0
    return out


cells = []
for i in range(9):
    row, col = divmod(i, 3)
    x0, y0 = round(col * W / 3) + INSET, round(row * H / 3) + INSET
    x1, y1 = round((col + 1) * W / 3) - INSET, round((row + 1) * H / 3) - INSET
    rgba = key_green(np.asarray(img.crop((x0, y0, x1, y1))))
    ys, xs = np.nonzero(rgba[..., 3] > 20)
    bb = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    cells.append((rgba, bb))
    print(f"cell {i} bbox={bb} size={bb[2]-bb[0]}x{bb[3]-bb[1]}")

cw = max(c[1][2] - c[1][0] for c in cells) + 40
ch = max(c[1][3] - c[1][1] for c in cells) + 40
print("canvas", cw, ch)

# the head is fixed across cells, so align by bbox centre (keeps the face pixel-stable)
info = []
for i, (rgba, bb) in enumerate(cells):
    im = Image.fromarray(rgba, "RGBA").crop(bb)
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    canvas.alpha_composite(im, ((cw - im.width) // 2, ch - im.height - 20))
    canvas.save(OUT / f"eye_{i:02d}.png")
    info.append(dict(i=i, bb=bb, w=im.width, h=im.height))

json.dump(info, open(ROOT / "out" / "eye_meta.json", "w"), indent=1)
print("WROTE", OUT, "frames:", len(info))
