"""Step the 8 cut-out frames at 8 fps over a simple floor to preview the walk feel."""

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(r"D:\数据opencode\projects\paper-walk")
FRAMES = ROOT / "out" / "sprite_frames"
TMP = ROOT / "out" / "_step"
TMP.mkdir(parents=True, exist_ok=True)

W, H = 1280, 720
GROUND = 668
HOLD = 4          # 8 poses x 4 frames @30fps = 7.5 poses/s
LOOPS = 3

sprite = [Image.open(FRAMES / f"walk_{i:02d}.png") for i in range(8)]
SH = 700
BASE_SRC = 742.0          # baseline row inside the 800px sprite canvas (see sheet.py)
sprites = []
for s in sprite:
    k = SH / s.height
    sprites.append((s.resize((round(s.width * k), SH), Image.LANCZOS), k))

HORIZON = 505
yy, xx = np.mgrid[0:H, 0:W]
base = np.zeros((H, W, 3), np.float32)
t = np.clip(yy / HORIZON, 0, 1)[..., None]
base[:] = np.stack([np.interp(yy / H, [0, 1], [0.030, 0.075]),
                    np.interp(yy / H, [0, 1], [0.036, 0.082]),
                    np.interp(yy / H, [0, 1], [0.048, 0.098])], axis=-1)
floor = (yy >= HORIZON)
ft = np.clip((yy - HORIZON) / (H - HORIZON), 0, 1)[..., None]
fcol = np.stack([np.interp(ft[..., 0], [0, 1], [0.105, 0.045]),
                 np.interp(ft[..., 0], [0, 1], [0.110, 0.048]),
                 np.interp(ft[..., 0], [0, 1], [0.122, 0.055])], axis=-1)
base[floor] = fcol[floor]
# soft light pool on the floor
pool = np.exp(-(((xx - W / 2) / 300.0) ** 2 + ((yy - GROUND) / 150.0) ** 2))
base += (pool * floor)[..., None] * np.array([0.10, 0.105, 0.115], np.float32)
bg = Image.fromarray((np.clip(base, 0, 1) * 255).astype(np.uint8), "RGB")

shadow_mask = np.zeros((60, 300), np.float32)
yy2, xx2 = np.mgrid[0:60, 0:300]
r2 = ((xx2 - 150) / 150.0) ** 2 + ((yy2 - 30) / 30.0) ** 2
shadow_mask = np.clip(1 - r2, 0, 1) ** 0.7

n = 0
for loop in range(LOOPS):
    for i, (sp, k) in enumerate(sprites):
        for _ in range(HOLD):
            canvas = bg.copy()
            x = (W - sp.width) // 2
            y = GROUND - round(BASE_SRC * k)
            sh = Image.fromarray((shadow_mask * 165).astype(np.uint8), "L").resize(
                (round(300 * 0.62), round(60 * 0.62)), Image.BILINEAR)
            canvas.paste((0, 0, 0), (x + sp.width // 2 - sh.width // 2, GROUND - sh.height // 2 + 4), sh)
            canvas.paste(sp, (x, y), sp)
            canvas.save(TMP / f"s{n:04d}.png")
            n += 1

print("frames", n)
out = ROOT / "out" / "walk_sprite.mp4"
subprocess.run(["ffmpeg", "-y", "-framerate", "30", "-i", str(TMP / "s%04d.png"),
                "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", str(out)], check=True,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print("WROTE", out, out.stat().st_size)
