#!/usr/bin/env python3
"""Fixed-step MP4 export using the upstream capture API. Run on a local engine server."""
import argparse
import base64
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time

from playwright.sync_api import sync_playwright

CAPTURE = r"""async ({advance, fps, width, height}) => {
  const api = window.__capture;
  if (advance) api.step(1, 1 / fps);
  const img = new Image();
  img.src = api.composite(true, "image/png");
  await img.decode();
  const canvas = document.createElement("canvas");
  canvas.width = width; canvas.height = height;
  const c = canvas.getContext("2d");
  const strip = Math.round(height * 0.067);
  c.drawImage(img, 0, 0, width, height - strip);
  c.fillStyle = "#111820";
  c.fillRect(0, height - strip, width, strip);
  const font = Math.max(10, Math.round(height / 48));
  c.font = font + "px sans-serif";
  c.fillStyle = "#f5f4ed";
  c.fillText("Built with cinematic-3d-battle-engine / Created by Keith Li", 12,
    height - strip + font + 3, width - 24);
  c.fillText("Sentinel-2 cloudless 2016 © EOX / Copernicus Sentinel data 2016 · Elevation: USGS", 12,
    height - strip + 2 * font + 6, width - 24);
  return canvas.toDataURL("image/png");
}"""

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=5050)
    p.add_argument("--seconds", type=float, default=10)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--height", type=int, default=720)
    p.add_argument("--shot", type=int, default=0)
    p.add_argument("--out", type=Path, default=Path("_battleforge/render.mp4"))
    p.add_argument("--chromium", default=os.environ.get("CHROMIUM_PATH") or shutil.which("chromium"))
    p.add_argument("--software", action="store_true", help="Use Chromium SwiftShader if GPU WebGL is unavailable")
    a = p.parse_args()
    n = round(a.seconds * a.fps)
    if not (0 < n <= 1800 and 1 <= a.fps <= 60 and 320 <= a.width <= 3840 and 240 <= a.height <= 2160 and a.width % 2 == a.height % 2 == 0 and 1 <= a.port <= 65535 and a.shot >= 0):
        p.error("Use even dimensions, 1-60 fps and 1-1800 frames per test.")
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            p.error(tool + " is required")
    out = a.out.resolve()
    if out.suffix.lower() != ".mp4":
        p.error("--out must end in .mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    page_errors, failed_tiles = [], []
    with tempfile.TemporaryDirectory(prefix="battleforge-", dir=out.parent) as temp:
        temp = Path(temp)
        video = temp / "render.mp4"
        with sync_playwright() as pw:
            options = {"headless": True, "args": ["--enable-webgl", "--ignore-gpu-blocklist"]}
            if a.chromium:
                options["executable_path"] = a.chromium
            if a.software:
                options["args"] += ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
            browser = pw.chromium.launch(**options)
            try:
                page = browser.new_page(viewport={"width": a.width, "height": a.height - round(a.height * .067)}, device_scale_factor=1)
                page.on("pageerror", lambda e: page_errors.append(str(e)))
                page.on("response", lambda r: failed_tiles.append(r.url) if "/lib/tiles/" in r.url and r.status >= 400 else None)
                page.on("requestfailed", lambda r: failed_tiles.append(r.url) if "/lib/tiles/" in r.url else None)
                page.goto("http://127.0.0.1:" + str(a.port) + "/?capture=1", wait_until="load", timeout=120000)
                page.wait_for_function("window.__capture && document.querySelector('#boot')?.classList.contains('gone')", timeout=120000)
                page.evaluate("document.fonts.ready")
                shots = page.evaluate("window.__capture.shots()")
                if a.shot >= shots:
                    raise ValueError("Shot index outside storyboard")
                page.evaluate("([shot, fps]) => window.__capture.seekToShot(shot, 85, 1/fps)", [a.shot, a.fps])
                if page_errors or failed_tiles:
                    raise RuntimeError(str({"page_errors": page_errors, "failed_tiles": failed_tiles}))
                for i in range(n):
                    data = page.evaluate(CAPTURE, {"advance": i > 0, "fps": a.fps, "width": a.width, "height": a.height})
                    if not data.startswith("data:image/png;base64,"):
                        raise RuntimeError("Capture did not return PNG")
                    frame = base64.b64decode(data.split(",", 1)[1], validate=True)
                    if frame[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", frame[16:24]) != (a.width, a.height):
                        raise RuntimeError("Frame dimensions or PNG signature incorrect")
                    (temp / ("frame-%06d.png" % i)).write_bytes(frame)
                    if i % a.fps == 0:
                        print(f"Captured {i+1}/{n}", flush=True)
                if page_errors or failed_tiles:
                    raise RuntimeError(str({"page_errors": page_errors, "failed_tiles": failed_tiles}))
            finally:
                browser.close()
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-framerate", str(a.fps), "-i", str(temp / "frame-%06d.png"), "-frames:v", str(n), "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(video)], check=True)
        result = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_streams", "-show_format", "-of", "json", str(video)]))
        stream = result["streams"][0]
        if (stream["width"], stream["height"], int(stream["nb_read_frames"])) != (a.width, a.height, n):
            raise RuntimeError("ffprobe did not confirm the requested frame count and dimensions")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(video), "-f", "null", "-"], check=True)
        result["render"] = {"wall_seconds": round(time.monotonic()-start, 2), "fps": a.fps, "frames": n, "shot": a.shot, "software_webgl": a.software, "audio": False, "status": "verified"}
        result["format"]["filename"] = str(out)
        shutil.copyfile(temp / "frame-000000.png", out.with_suffix(".first.png"))
        shutil.copyfile(temp / ("frame-%06d.png" % (n-1)), out.with_suffix(".last.png"))
        video.replace(out)
        out.with_suffix(".json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Verified {out}: {n} frames, {a.width}x{a.height}")

if __name__ == "__main__":
    main()
