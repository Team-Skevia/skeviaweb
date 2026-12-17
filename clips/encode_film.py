"""
Grade the rendered frames and write the homepage film and its stills.

  uv run --no-project --python 3.11 --with pillow --with numpy --with imageio-ffmpeg python -I encode_film.py <frames folder>

Writes into ../assets: anvil-hero.mp4 (1080p), anvil-hero-720.mp4 (phones),
anvil-hero-start.jpg (the poster, first frame) and anvil-hero-end.jpg (the last frame, for reduced motion).
The grade is a lens vignette (corners about 55% of the centre) with a touch less blue.
"""

import glob
import os
import subprocess
import sys

import imageio_ffmpeg
import numpy as np
from PIL import Image

FPS = 30
frames_dir = os.path.abspath(sys.argv[1])
assets = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")
frames = sorted(glob.glob(os.path.join(frames_dir, "frame_*.png")))
if not frames:
    sys.exit("no frames in " + frames_dir)

w, h = Image.open(frames[0]).size
yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
r = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2))
vig = (0.98 - 0.06 * r - 0.19 * r * r)[..., None] * np.array([1.0, 1.0, 0.985], np.float32)


def graded(path):
    a = np.asarray(Image.open(path).convert("RGB"), np.float32) * vig
    return np.clip(a + 0.5, 0, 255).astype(np.uint8)


ff = imageio_ffmpeg.get_ffmpeg_exe()


def encoder(out, crf, scale=None):
    vf = ["-vf", f"scale={scale}:-2:flags=lanczos"] if scale else []
    return subprocess.Popen(
        [ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS),
         "-i", "-", *vf, "-c:v", "libx264", "-preset", "veryslow", "-crf", str(crf), "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", "-an", out],
        stdin=subprocess.PIPE,
    )


big = encoder(os.path.join(assets, "anvil-hero.mp4"), 22)
small = encoder(os.path.join(assets, "anvil-hero-720.mp4"), 24, scale=1280)
for i, f in enumerate(frames):
    px = graded(f)
    big.stdin.write(px.tobytes())
    small.stdin.write(px.tobytes())
    if i == 0:
        Image.fromarray(px).save(os.path.join(assets, "anvil-hero-start.jpg"), quality=84, optimize=True)
    if i == len(frames) - 1:
        Image.fromarray(px).save(os.path.join(assets, "anvil-hero-end.jpg"), quality=84, optimize=True)
for p in (big, small):
    p.stdin.close()
    p.wait()
print("encoded", len(frames), "frames")
