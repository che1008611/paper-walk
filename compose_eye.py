"""Walk loop with a punch-in eye insert on the face."""

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(r"D:\数据opencode\projects\paper-walk")
WALK = ROOT / "out" / "sprite_frames"
EYES = ROOT / "out" / "eye_frames"
TMP = ROOT / "out" / "_step2"
TMP.mkdir(parents=True, exist_ok=True)

W, H = 1280, 720
GROUND = 668
HORIZON = 505
BASE_SRC = 742.0
WALK_SH = 700
HOLD = 4

# ---------- backdrop ----------
yy, xx = np.mgrid[0:H, 0:W]
base = np.zeros((H, W, 3), np.float32)
base[:] = np.stack([np.interp(yy / H, [0, 1], [0.030, 0.075]),
                    np.interp(yy / H, [0, 1], [0.036, 0.082]),
                    np.interp(yy / H, [0, 1], [0.048, 0.098])], axis=-1)
floor = yy >= HORIZON
ft = np.clip((yy - HORIZON) / (H - HORIZON), 0, 1)[..., None]
fcol = np.stack([np.interp(ft[..., 0], [0, 1], [0.105, 0.045]),
                 np.interp(ft[..., 0], [0, 1], [0.110, 0.048]),
                 np.interp(ft[..., 0], [0, 1], [0.122, 0.055])], axis=-1)
base[floor] = fcol[floor]
pool = np.exp(-(((xx - W / 2) / 300.0) ** 2 + ((yy - GROUND) / 150.0) ** 2))
base += (pool * floor)[..., None] * np.array([0.10, 0.105, 0.115], np.float32)
BG = Image.fromarray((np.clip(base, 0, 1) * 255).astype(np.uint8), "RGB")

# darker backdrop for the close-up so the face pops
yy2, xx2 = np.mgrid[0:H, 0:W]
tb = np.exp(-(((xx2 - W / 2) / 520.0) ** 2 + ((yy2 - 330) / 380.0) ** 2))
cbase = np.stack([np.full((H, W), 0.014), np.full((H, W), 0.016), np.full((H, W), 0.021)], -1)
cbase += tb[..., None] * np.array([0.055, 0.052, 0.048], np.float32)
BG_EYE = Image.fromarray((np.clip(cbase, 0, 1) * 255).astype(np.uint8), "RGB")

shadow_mask = np.zeros((60, 300), np.float32)
sy, sx = np.mgrid[0:60, 0:300]
shadow_mask = np.clip(1 - (((sx - 150) / 150.0) ** 2 + ((sy - 30) / 30.0) ** 2), 0, 1) ** 0.7

walk = [Image.open(WALK / f"walk_{i:02d}.png") for i in range(8)]
kw = WALK_SH / walk[0].height
walk = [(s.resize((round(s.width * kw), WALK_SH), Image.LANCZOS)) for s in walk]

# ---------- close-up plate ----------
eye_raw = Image.open(EYES / "eye_00.png")
ew, eh = eye_raw.size
CROP_TOP = 161                                   # put the eyes at ~45% of the plate
CROP = (0, CROP_TOP, ew, CROP_TOP + round(ew * 9 / 16))
PLATE = (1280, 720)
eyes = [Image.open(EYES / f"eye_{i:02d}.png").crop(CROP).resize(PLATE, Image.LANCZOS)
        for i in range(9)]

n = 0


def shot(img, push=1.0, bg=BG, ground=True, shadow=True):
    global n
    canvas = bg.copy()
    if push != 1.0:
        w2, h2 = round(img.width * push), round(img.height * push)
        img = img.resize((w2, h2), Image.LANCZOS)
    x = (W - img.width) // 2
    y = (H - img.height) // 2 if not ground else GROUND - round(BASE_SRC * kw * push)
    if shadow:
        sh = Image.fromarray((shadow_mask * 165).astype(np.uint8), "L").resize((186, 37), Image.BILINEAR)
        canvas.paste((0, 0, 0), (x + img.width // 2 - sh.width // 2, GROUND - sh.height // 2 + 4), sh)
    canvas.paste(img, (x, y), img)
    canvas.save(TMP / f"s{n:04d}.png")
    n += 1


# A: walk
for i in range(8):
    for _ in range(HOLD):
        shot(walk[i])
# B: punch-in on the eyes
seq = list(range(0, 7)) * 1 + [7] * 1 + [8] * 1
holds = [4] * 7 + [4, 5]
for i, k in zip(seq, holds):
    for j in range(k):
        shot(eyes[i], push=1.0 + 0.045 * (j / max(1, k - 1)), bg=BG_EYE, ground=False, shadow=False)
# C: back to the walk
for i in range(8):
    for _ in range(HOLD):
        shot(walk[i])

print("frames", n)
out = ROOT / "out" / "walk_with_eyes.mp4"
subprocess.run(["ffmpeg", "-y", "-framerate", "30", "-i", str(TMP / "s%04d.png"),
                "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", str(out)], check=True,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print("WROTE", out, out.stat().st_size)
