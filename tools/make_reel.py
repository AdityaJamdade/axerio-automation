#!/usr/bin/env python3
"""Cut an account's homepage reel from its part videos. Needs ffmpeg.

Usage:  python tools/make_reel.py mobplot [--src DIR]
Reads accounts[].reel in content/data.json and writes, into src/assets/video/<id>/:
  reel.mp4 + reel.jpg   the montage that plays in the homepage phone
  clip.mp4 + clip.jpg   the open part, for the "Voting now" box on the account page
Then run tools/build.py.
"""
import argparse
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
D = json.loads((ROOT / "content" / "data.json").read_text(encoding="utf-8"))
W, H, FPS, CRF = 540, 960, 25, 27


def cut(segments, src, out):
    args, filt = [], []
    for i, s in enumerate(segments):
        args += ["-ss", f'{s["start"]}', "-t", f'{s["end"] - s["start"]:.3f}', "-i", str(src / s["file"])]
        filt.append(f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                    f"fps={FPS},setsar=1,format=yuv420p[v{i}]")
    n = len(segments)
    graph = ";".join(filt) + ";" + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[out]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex", graph, "-map", "[out]", "-an",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", str(CRF), "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(out)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "0.4", "-i", str(out), "-frames:v", "1", "-q:v", "4",
                    str(out.with_suffix(".jpg"))], check=True)
    print(f"{out.relative_to(ROOT)}  {out.stat().st_size // 1024} KB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("account")
    ap.add_argument("--src", help="folder the segment files are relative to")
    a = ap.parse_args()
    acct = next(x for x in D["accounts"] if x["id"] == a.account)
    reel = acct["reel"]
    src = Path(a.src) if a.src else (ROOT / reel["source_dir"]).resolve()
    out = ROOT / "src" / "assets" / "video" / acct["id"]
    out.mkdir(parents=True, exist_ok=True)
    cut(reel["segments"], src, out / "reel.mp4")
    if reel.get("clip"):
        cut([reel["clip"]], src, out / "clip.mp4")


if __name__ == "__main__":
    main()
