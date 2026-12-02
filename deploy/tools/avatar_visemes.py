"""Build Amigo's mouth-shape sprite from her talking clip (run with the talking-avatar environment, which has
face_alignment):

    ~/.local/share/amigo-kms/talking/venv/bin/python deploy/tools/avatar_visemes.py talking.mp4 out.jpg out.json

Measures the inner-lip opening in every frame (68-point landmarks), keeps frames whose head position matches the first
frame (so switching frames never makes the head jump), and picks LEVELS frames from closed to wide open. Writes a
sprite sheet (COLS×ROWS tiles) and its description. The app shows tile n while the spoken answer's loudness is level n."""
import json
import sys

import imageio.v2 as imageio
import numpy as np
from PIL import Image

LEVELS, COLS, TILE_W = 16, 4, 256   # tile height follows the clip's shape


def main(src: str, out_img: str, out_json: str) -> None:
    import face_alignment
    fa = face_alignment.FaceAlignment(face_alignment.LandmarksType.TWO_D, device="cpu", flip_input=False)
    frames = [np.asarray(f)[:, :, :3] for f in imageio.get_reader(src)]
    pts, opening = [], []
    for fr in frames:
        lm = fa.get_landmarks(fr)
        if not lm:
            pts.append(None); opening.append(None); continue
        p = lm[0]
        face_h = np.linalg.norm(p[8] - p[27])                       # chin to nose bridge
        inner = np.mean([np.linalg.norm(p[61 + i] - p[67 - i]) for i in range(3)])  # inner lips 61-63 vs 67-65
        pts.append(p); opening.append(inner / face_h)
    ref = next(p for p in pts if p is not None)
    ok = [i for i, p in enumerate(pts) if p is not None and np.abs(p[27:36] - ref[27:36]).mean() < 2.5]   # nose: head still
    if len(ok) < LEVELS:
        ok = [i for i, p in enumerate(pts) if p is not None]
    o = np.array([opening[i] for i in ok])
    lo, hi = np.percentile(o, 2), np.percentile(o, 98)
    picked = []
    for lvl in range(LEVELS):
        target = lo + (hi - lo) * lvl / (LEVELS - 1)
        picked.append(ok[int(np.argmin(np.abs(o - target)))])
    rows = (LEVELS + COLS - 1) // COLS
    fh, fw = frames[0].shape[:2]
    # the tiles cover only the face (from the brows to below the chin), so the lips stay sharp in a waist-up clip
    x0, y0 = ref[:, 0].min(), ref[:, 1].min()
    x1, y1 = ref[:, 0].max(), ref[:, 1].max()
    cx, cy, side = (x0 + x1) / 2, (y0 + y1) / 2 + (y1 - y0) * 0.05, max(x1 - x0, y1 - y0) * 1.35
    bx0, by0 = int(max(0, cx - side / 2)), int(max(0, cy - side / 2))
    bx1, by1 = int(min(fw, cx + side / 2)), int(min(fh, cy + side / 2))
    tw = TILE_W
    th = int(round(tw * (by1 - by0) / (bx1 - bx0)))
    sheet = Image.new("RGB", (COLS * tw, rows * th))
    for n, i in enumerate(picked):
        tile = Image.fromarray(frames[i][by0:by1, bx0:bx1]).resize((tw, th), Image.LANCZOS)
        sheet.paste(tile, ((n % COLS) * tw, (n // COLS) * th))
    box = [round(bx0 / fw, 4), round(by0 / fh, 4), round((bx1 - bx0) / fw, 4), round((by1 - by0) / fh, 4)]
    sheet.save(out_img, "JPEG", quality=84, optimize=True, progressive=True)
    meta = {"levels": LEVELS, "cols": COLS, "rows": rows, "tile_w": tw, "tile_h": th, "box": box, "frames": picked,
            "opening": [round(float(opening[i]), 4) for i in picked], "usable_frames": len(ok), "total_frames": len(frames)}
    json.dump(meta, open(out_json, "w"))
    print(json.dumps(meta))


if __name__ == "__main__":
    main(*sys.argv[1:4])
