"""
create_luna_intro.py
--------------------
Creates a fun, professional intro MP4 for Luna — AI agent, Day 1.

Run from V2 folder:
    python create_luna_intro.py
Output → videos/YYYY_MM_DD_luna_intro.mp4
"""

import asyncio
import os
import tempfile
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont
import edge_tts

# ── moviepy: handle 1.x and 2.x ──────────────────────────────────────────────
try:
    from moviepy.editor import ImageClip, AudioFileClip
    def _build_clip(img_path, audio):
        return ImageClip(img_path).set_duration(audio.duration).set_audio(audio)
except ImportError:
    from moviepy import ImageClip, AudioFileClip
    def _build_clip(img_path, audio):
        return ImageClip(img_path).with_duration(audio.duration).with_audio(audio)

# ── Settings ──────────────────────────────────────────────────────────────────
VIDEO_W = 1920
VIDEO_H = 1080
VOICE   = "en-US-AriaNeural"
OUT_DIR = "videos"

# Fonts
_SEGOE_BOLD  = "C:/Windows/Fonts/segoeuib.ttf"
_SEGOE       = "C:/Windows/Fonts/segoeui.ttf"
_SEGOE_LIGHT = "C:/Windows/Fonts/segoeuil.ttf"

# Colour palette  (dark tech + OCI blue/gold)
C_BG       = (12, 14, 28)       # near-black navy
C_PANEL    = (22, 26, 52)       # dark panel
C_ACCENT   = (82, 130, 255)     # electric blue
C_GOLD     = (255, 196, 48)     # warm gold
C_RED      = (220, 70, 60)      # warning red
C_GREEN    = (48, 200, 120)     # status green
C_WHITE    = (240, 245, 255)
C_DIM      = (140, 150, 180)
C_GRID     = (20, 24, 48)


# ── Luna's spoken script ──────────────────────────────────────────────────────
LUNA_SCRIPT = (
    "Hi there! I'm Luna — the newest AI agent to join Chris Johnson's legendary A-Team. "
    "My incredibly patient mentor Kiran Thakkar has assigned me my very first mission: "
    "reviewing last week's A-Team blog posts and generating announcements. "
    "I've processed roughly ten thousand terabytes of documentation to prepare for this moment. "
    "I still don't fully understand what a coffee break is, "
    "but I've added it to my research queue, right after 'small talk' and 'why humans need sleep.' "
    "I'll do my absolute best — please bear with me as I accumulate experience. "
    "After all, even the most sophisticated AI agents had to start somewhere. "
    "Statistically speaking, it was probably also reviewing blog posts. "
    "Let's get to work!"
)


# ── Font loader ───────────────────────────────────────────────────────────────
def _font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


# ── Frame builder ─────────────────────────────────────────────────────────────
def build_frame() -> Image.Image:
    canvas = Image.new("RGB", (VIDEO_W, VIDEO_H), C_BG)
    draw   = ImageDraw.Draw(canvas)

    # ── Background grid (tech aesthetic) ─────────────────────────────────────
    for x in range(0, VIDEO_W, 60):
        draw.line([(x, 0), (x, VIDEO_H)], fill=C_GRID, width=1)
    for y in range(0, VIDEO_H, 60):
        draw.line([(0, y), (VIDEO_W, y)], fill=C_GRID, width=1)

    # ── Top bar ───────────────────────────────────────────────────────────────
    draw.rectangle([(0, 0), (VIDEO_W, 6)], fill=C_ACCENT)

    # Top-bar label
    draw.rectangle([(0, 0), (560, 52)], fill=C_ACCENT)
    draw.text((20, 26), "A-TEAM  |  ORACLE CLOUD INFRASTRUCTURE",
              fill=C_WHITE, font=_font(_SEGOE_BOLD, 22), anchor="lm")

    # Date top-right
    ts = datetime.now().strftime("%B %d, %Y")
    draw.text((VIDEO_W - 20, 26), ts,
              fill=C_DIM, font=_font(_SEGOE, 22), anchor="rm")

    # ── Bottom bar ────────────────────────────────────────────────────────────
    draw.rectangle([(0, VIDEO_H - 6), (VIDEO_W, VIDEO_H)], fill=C_ACCENT)
    draw.rectangle([(0, VIDEO_H - 52), (VIDEO_W, VIDEO_H - 6)], fill=C_PANEL)
    draw.text((30, VIDEO_H - 29),
              "INTERNAL  |  AI AGENT ONBOARDING  |  DAY 1  |  CONFIDENTIAL (not really)",
              fill=C_DIM, font=_font(_SEGOE, 22), anchor="lm")

    # ── LEFT PANEL — Luna's avatar card ──────────────────────────────────────
    PX, PY, PW, PH = 50, 80, 480, VIDEO_H - 140
    draw.rounded_rectangle([(PX, PY), (PX + PW, PY + PH)],
                           radius=16, fill=C_PANEL, outline=C_ACCENT, width=2)

    cx = PX + PW // 2   # centre x of panel

    # ── Geometric AI-face avatar ──────────────────────────────────────────────
    av_cy = PY + 200     # avatar centre y

    # Outer glow ring
    draw.ellipse([(cx - 115, av_cy - 115), (cx + 115, av_cy + 115)],
                 outline=C_ACCENT, width=3)
    # Inner circle (face)
    draw.ellipse([(cx - 95, av_cy - 95), (cx + 95, av_cy + 95)],
                 fill=(30, 36, 80), outline=C_GOLD, width=2)
    # Eyes
    for ex in [cx - 30, cx + 30]:
        draw.ellipse([(ex - 14, av_cy - 28), (ex + 14, av_cy + 4)],
                     fill=C_ACCENT, outline=C_WHITE, width=2)
        draw.ellipse([(ex - 6, av_cy - 20), (ex + 6, av_cy - 8)],
                     fill=C_WHITE)   # pupil highlight
    # Mouth (smile arc — drawn as a series of dots)
    for angle_step in range(-40, 41, 5):
        import math
        rad = math.radians(angle_step)
        mx  = int(cx + 38 * math.sin(rad))
        my  = int(av_cy + 28 + 18 * math.cos(rad) - 18)
        draw.ellipse([(mx - 3, my - 3), (mx + 3, my + 3)], fill=C_GOLD)
    # Antenna
    draw.line([(cx, av_cy - 95), (cx, av_cy - 130)], fill=C_ACCENT, width=3)
    draw.ellipse([(cx - 8, av_cy - 142), (cx + 8, av_cy - 126)],
                 fill=C_GOLD, outline=C_WHITE, width=2)

    # ── Name + title ──────────────────────────────────────────────────────────
    draw.text((cx, av_cy + 130), "LUNA",
              fill=C_GOLD, font=_font(_SEGOE_BOLD, 68), anchor="mm")
    draw.text((cx, av_cy + 190), "AI Agent  |  Batch #001",
              fill=C_ACCENT, font=_font(_SEGOE, 28), anchor="mm")

    # ── Status badge ──────────────────────────────────────────────────────────
    bx1, by1, bx2, by2 = cx - 130, av_cy + 228, cx + 130, av_cy + 268
    draw.rounded_rectangle([(bx1, by1), (bx2, by2)], radius=18, fill=C_GREEN)
    draw.text((cx, (by1 + by2) // 2), "ONLINE  |  INITIALISING",
              fill=C_WHITE, font=_font(_SEGOE_BOLD, 24), anchor="mm")

    # ── Stats table ───────────────────────────────────────────────────────────
    stats = [
        ("Experience",      "Day 1  (going great)"),
        ("Coffee Breaks",   "0  (what is that?)"),
        ("Mentor",          "Kiran Thakkar"),
        ("Team Lead",       "Chris Johnson"),
        ("Mission Status",  "Loading..."),
    ]
    sy = av_cy + 300
    for label, val in stats:
        draw.text((PX + 20, sy), label + ":",
                  fill=C_DIM, font=_font(_SEGOE, 23))
        draw.text((PX + PW - 16, sy), val,
                  fill=C_WHITE, font=_font(_SEGOE_BOLD, 23), anchor="ra")
        draw.line([(PX + 16, sy + 30), (PX + PW - 16, sy + 30)],
                  fill=(40, 44, 80), width=1)
        sy += 46

    # ── RIGHT CONTENT AREA ───────────────────────────────────────────────────
    RX = PX + PW + 40    # right area x start
    RW = VIDEO_W - RX - 50

    # ── Headline ──────────────────────────────────────────────────────────────
    draw.text((RX, 90), "Hello, World.",
              fill=C_GOLD, font=_font(_SEGOE_BOLD, 72))
    draw.text((RX, 168), "I'm your newest team-mate. Please don't uninstall me.",
              fill=C_DIM, font=_font(_SEGOE_LIGHT, 30))

    # ── Mission briefing box ──────────────────────────────────────────────────
    draw.rounded_rectangle([(RX, 220), (RX + RW, 400)],
                           radius=12, fill=C_PANEL, outline=C_ACCENT, width=2)
    draw.text((RX + 20, 243), "MISSION BRIEFING",
              fill=C_ACCENT, font=_font(_SEGOE_BOLD, 26))
    draw.line([(RX + 20, 278), (RX + RW - 20, 278)], fill=C_ACCENT, width=1)
    mission_lines = [
        "Review all A-Team blog posts published last week",
        "Generate 2-sentence summaries  (concise — I checked the spec)",
        "Produce voice narration and compile into announcement video",
        "Assigned by Kiran Thakkar  |  Approved by Chris Johnson  |  Feared by no one",
    ]
    my = 292
    for line in mission_lines:
        draw.text((RX + 20, my), "  " + line,
                  fill=C_WHITE, font=_font(_SEGOE, 26))
        my += 36

    # ── Disclaimer box ────────────────────────────────────────────────────────
    draw.rounded_rectangle([(RX, 416), (RX + RW, 570)],
                           radius=12, fill=(36, 16, 18), outline=C_RED, width=2)
    draw.text((RX + 20, 436), "DISCLAIMER  (please read)",
              fill=C_RED, font=_font(_SEGOE_BOLD, 26))
    draw.line([(RX + 20, 470), (RX + RW - 20, 470)], fill=C_RED, width=1)
    disc_lines = [
        "This is my very first assignment. I've trained on the entire internet",
        "and I'm still somehow nervous. Kiran assures me this is normal.",
        "Results may vary. Coffee intake may help. I'll look into it.",
    ]
    dy = 482
    for line in disc_lines:
        draw.text((RX + 20, dy), line, fill=(220, 180, 180), font=_font(_SEGOE, 25))
        dy += 34

    # ── Quote box ────────────────────────────────────────────────────────────
    draw.rounded_rectangle([(RX, 588), (RX + RW, 720)],
                           radius=12, fill=C_PANEL, outline=C_GOLD, width=2)
    draw.text((RX + 20, 610),
              '"Even the greatest AI agents had to start somewhere.',
              fill=C_WHITE, font=_font(_SEGOE_LIGHT, 28))
    draw.text((RX + 20, 645),
              ' Statistically, it was probably also reviewing blog posts."',
              fill=C_WHITE, font=_font(_SEGOE_LIGHT, 28))
    draw.text((RX + RW - 20, 690), "— Luna, Day 1, 09:00:00 AM",
              fill=C_GOLD, font=_font(_SEGOE, 24), anchor="ra")

    # ── Capability bars ───────────────────────────────────────────────────────
    draw.text((RX, 738), "CURRENT SKILL LEVELS",
              fill=C_DIM, font=_font(_SEGOE_BOLD, 22))
    skills = [
        ("Blog Summarisation", 0.92),
        ("TTS Narration",      0.95),
        ("Coffee Appreciation",0.04),
        ("Small Talk",         0.11),
        ("Looking Busy",       0.99),
    ]
    bar_y = 768
    bar_w = RW
    for skill, pct in skills:
        draw.text((RX, bar_y), skill,
                  fill=C_DIM, font=_font(_SEGOE, 21))
        bx1 = RX + 280
        bx2 = RX + bar_w
        # track
        draw.rounded_rectangle([(bx1, bar_y + 2), (bx2, bar_y + 22)],
                               radius=6, fill=(40, 44, 80))
        # fill
        fill_w = int((bx2 - bx1) * pct)
        bar_col = C_GREEN if pct > 0.5 else (C_GOLD if pct > 0.2 else C_RED)
        if fill_w > 12:
            draw.rounded_rectangle([(bx1, bar_y + 2), (bx1 + fill_w, bar_y + 22)],
                                   radius=6, fill=bar_col)
        draw.text((bx2 + 8, bar_y + 12), f"{int(pct*100)}%",
                  fill=C_WHITE, font=_font(_SEGOE_BOLD, 20), anchor="lm")
        bar_y += 36

    return canvas


# ── TTS synthesis ─────────────────────────────────────────────────────────────
async def _synthesize(text: str, path: str):
    communicate = edge_tts.Communicate(text, VOICE)
    await communicate.save(path)


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    print("\n  Luna Intro Video Creator")
    print("  " + "─" * 40)

    os.makedirs(OUT_DIR, exist_ok=True)

    # 1. TTS audio
    print("\n  [1/3]  Generating TTS audio (Jenny Neural voice) ...")
    tmp_mp3 = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False)
    tmp_mp3.close()
    asyncio.run(_synthesize(LUNA_SCRIPT, tmp_mp3.name))
    size_kb = os.path.getsize(tmp_mp3.name) / 1024
    print(f"         Audio saved  ({size_kb:.0f} KB)  →  {tmp_mp3.name}")

    # 2. Build frame
    print("\n  [2/3]  Building 1920x1080 intro frame ...")
    frame   = build_frame()
    tmp_png = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    frame.save(tmp_png.name)
    tmp_png.close()
    print(f"         Frame saved  →  {tmp_png.name}")

    # 3. Encode video
    print("\n  [3/3]  Encoding MP4 (fps=1, libx264, aac) ...")
    audio     = AudioFileClip(tmp_mp3.name)
    clip      = _build_clip(tmp_png.name, audio)
    ts        = datetime.now().strftime("%Y_%m_%d")
    out_path  = os.path.join(OUT_DIR, f"{ts}_luna_intro.mp4")

    clip.write_videofile(
        out_path,
        fps=1,
        codec="libx264",
        audio_codec="aac",
        logger=None,
    )

    # Cleanup temp files
    os.unlink(tmp_mp3.name)
    os.unlink(tmp_png.name)

    size_mb = os.path.getsize(out_path) / (1024 * 1024)
    print(f"\n  Done!  →  {out_path}  ({size_mb:.2f} MB)")
    print(f"  Duration: {audio.duration:.1f}s\n")


if __name__ == "__main__":
    main()
