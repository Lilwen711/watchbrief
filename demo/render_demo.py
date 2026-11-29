"""Render the Watchbrief demo video from the verbatim output of a real run.

Method (see DEMO.md): a real unattended run was executed in this repo
(`./run.sh --mode live`, run 20261129-020931) and its complete stdout was
captured verbatim. This script replays that transcript as a terminal
screencast — typed commands, then the real output lines, scrolling — and
encodes it to MP4 with ffmpeg. No terminal emulator is installed on this
build machine, so frames are drawn with PIL (DejaVu Sans Mono) instead of
screen-captured; the *content* of every frame is the real run output,
unmodified (only wrapped at 95 columns for legibility).

Usage (from the repo root):
    python3 demo/render_demo.py
Output: demo/watchbrief-demo.mp4 (1280x720, 10 fps, H.264)
"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap

from PIL import Image, ImageDraw, ImageFont

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Verbatim transcript of the real run (also kept in the goal workspace's
# hidden_files as the internal record). Copied into demo/ so the render
# stays reproducible from the published repo alone.
TRANSCRIPT = os.path.join(REPO, "demo", "demo-transcript.txt")
FRAMES_DIR = os.path.join(REPO, "demo", "frames")
OUT_MP4 = os.path.join(REPO, "demo", "watchbrief-demo.mp4")

W, H = 1280, 720
FPS = 10
BG = (13, 17, 23)
FG = (230, 237, 243)
MUTED = (139, 148, 158)
GREEN = (63, 185, 80)
BLUE = (121, 192, 255)
AMBER = (210, 153, 34)
WRAP = 95
MAX_LINES = 23


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    for path in (
        f"/usr/share/fonts/truetype/dejavu/{name}.ttf",
        f"/usr/share/fonts/truetype/noto/{name}.ttf",
    ):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


FONT = _font("DejaVuSansMono", 20)
FONT_BOLD = _font("DejaVuSansMono-Bold", 20)
TITLE_FONT = _font("DejaVuSans-Bold", 64)
SUB_FONT = _font("DejaVuSans", 26)
SMALL_FONT = _font("DejaVuSansMono", 18)


def card_frame(title: str, lines: list[str]) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((80, 250), title, font=TITLE_FONT, fill=FG)
    y = 350
    for line in lines:
        d.text((82, y), line, font=SUB_FONT, fill=MUTED)
        y += 44
    d.text((82, 640), "Watchbrief · Agentware 2026 · Research & Study",
           font=SMALL_FONT, fill=MUTED)
    return img


def terminal_frame(visible: list[tuple[str, str]], typing: str = "") -> Image.Image:
    """visible: list of (kind, text) where kind is 'cmd' | 'out' | 'blank'."""
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 44], fill=(22, 27, 34))
    d.text((16, 10), "watchbrief — demo run (real output, replayed)",
           font=SMALL_FONT, fill=MUTED)
    y = 62
    for kind, text in visible:
        if kind == "cmd":
            d.text((16, y), "$", font=FONT_BOLD, fill=GREEN)
            d.text((40, y), text, font=FONT_BOLD, fill=FG)
        elif kind == "blank":
            pass
        else:
            colour = BLUE if text.startswith("#") else FG
            d.text((16, y), text, font=FONT, fill=colour)
        y += 27
    if typing:
        d.text((16, y), "$", font=FONT_BOLD, fill=GREEN)
        d.text((40, y), typing, font=FONT_BOLD, fill=FG)
        w = FONT_BOLD.getlength(typing)
        d.rectangle([40 + w + 4, y + 2, 40 + w + 14, y + 22], fill=FG)
    return img


def main() -> int:
    with open(TRANSCRIPT, encoding="utf-8") as fh:
        raw_lines = fh.read().splitlines()

    # Split transcript into (kind, text) entries; wrap long lines.
    entries: list[tuple[str, str]] = []
    for line in raw_lines:
        if line.startswith("$ "):
            entries.append(("cmd", line[2:]))
        elif line == "":
            entries.append(("blank", ""))
        else:
            for part in textwrap.wrap(line, WRAP) or [""]:
                entries.append(("out", part))

    os.makedirs(FRAMES_DIR, exist_ok=True)
    frames: list[Image.Image] = []

    def hold(img: Image.Image, seconds: float) -> None:
        for _ in range(max(1, int(seconds * FPS))):
            frames.append(img)

    # Title card.
    hold(card_frame("Watchbrief", [
        "One unattended run — from trigger to brief.",
        "./run.sh --mode live  ·  no keys  ·  $0",
    ]), 4.0)

    visible: list[tuple[str, str]] = []
    for kind, text in entries:
        if kind == "cmd":
            # Type the command, then commit it.
            for i in range(1, len(text) + 1, 2):
                frames.append(terminal_frame(visible, text[:i]))
            frames.append(terminal_frame(visible, text))
            visible.append(("cmd", text))
            hold(terminal_frame(visible), 0.6)
        elif kind == "blank":
            visible.append(("blank", ""))
            if len(visible) > MAX_LINES:
                visible.pop(0)
            hold(terminal_frame(visible), 0.3)
        else:
            visible.append(("out", text))
            if len(visible) > MAX_LINES:
                visible.pop(0)
            hold(terminal_frame(visible), 0.55)

    hold(terminal_frame(visible), 1.5)

    # End card — figures are from the real run (see DEMO.md).
    hold(card_frame("Done.", [
        "40 new items · 0 quarantined",
        "brief: data/briefs/2026-11-29.md",
        "trace: traces/20261129-020931.jsonl — 137 events",
        "cost $0 · runtime ~10 s · one-key stop: data/kill-switch",
    ]), 4.0)

    for i, img in enumerate(frames):
        img.save(os.path.join(FRAMES_DIR, f"frame{i:04d}.png"))
    print(f"{len(frames)} frames, {len(frames) / FPS:.1f}s at {FPS} fps")

    cmd = ["ffmpeg", "-y", "-framerate", str(FPS),
           "-i", os.path.join(FRAMES_DIR, "frame%04d.png"),
           "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", OUT_MP4]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stderr[-2000:], file=sys.stderr)
        return 1
    # Clean up frames; the mp4 is the deliverable.
    for name in os.listdir(FRAMES_DIR):
        os.remove(os.path.join(FRAMES_DIR, name))
    os.rmdir(FRAMES_DIR)
    size = os.path.getsize(OUT_MP4)
    print(f"wrote {OUT_MP4} ({size / 1024:.0f} KiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
