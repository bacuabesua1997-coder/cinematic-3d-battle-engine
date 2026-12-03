# BattleForge Render Lab — phase 1

This branch keeps the upstream engine, scenario and license files unchanged. The exporter calls the existing documented capture API rather than patching the renderer.

## Prerequisites
- Python 3.10+ and Playwright (install the package and Chromium)
- Node.js 18+ and FFmpeg/ffprobe
- Internet access for initial terrain and imagery setup; keep downloaded tiles out of Git.

From repository root:
```bash
node tools/validate.mjs
node tools/check-agnostic.mjs
node tools/fetch_tiles.mjs
python -m pip install playwright
python -m playwright install chromium
NO_OPEN=1 node tools/serve.js
```

In a separate terminal:
```bash
python battleforge/capture.py --seconds 10 --width 1280 --height 720 --fps 30 --software
```

Outputs: _battleforge/render.mp4, first and last PNG frames and a JSON ffprobe report. Review both stills and the actual movie. The exporter rejects missing terrain tiles and page errors, checks the exact frame count and dimensions, and decodes the completed MP4 before publishing it. The attribution strip reserves space for upstream engine and map credits. Output is silent.

## Status
- Upstream README, AGENTS.md, PLAYBOOK.md, app.js, tile fetcher and third-party notices inspected.
- Separate procedural 3D camera study rendered and decoded locally: 9 seconds, 1280x720, 30 fps, 270 H.264 frames. It is not the upstream engine and contains fictional terrain.
- Upstream browser export implementation: committed but not yet verified end-to-end; local GitHub DNS access blocked. Do not confuse the procedural test with a successful upstream test.
- First acceptance gate: a real 300-frame 720p upstream MP4, no missing tiles or browser errors, visual review and reproducible timing. If the original demo cannot render, record the exact failure.
- Keep existing author and tile attributions. Review third-party licenses before distribution. Use the fictional bundled demo for the initial technical test; no invented historical facts.
- No dashboard, database, authentication, paid infrastructure, or audio integration in phase 1.

## Next engineering task for Codex
Read AGENTS.md and PLAYBOOK.md. Audit battleforge/capture.py, then execute the acceptance gate. Report failures honestly and attach the actual rendered file, representative frames and ffprobe JSON. Work only on this branch; keep upstream core unchanged. Do not merge until the render is visually checked.
