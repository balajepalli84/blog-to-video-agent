"""
Tool: create_video
Combines all processed articles into a single 1080p MP4.
Each article = its image (or OCI fallback) + its TTS audio, concatenated in order.
"""

import asyncio
import os
import re
import tempfile
from datetime import datetime
from urllib.parse import urlparse

import edge_tts
from PIL import Image, ImageDraw, ImageFont
from curl_cffi import requests as curl_requests
from io import BytesIO

from debug import log, section   # ← debug helpers

# ── moviepy: handle 1.x and 2.x APIs ─────────────────────────────────────────
try:
    from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips

    def _build_clip(img_path, audio):
        return ImageClip(img_path).set_duration(audio.duration).set_audio(audio)

except ImportError:
    from moviepy import ImageClip, AudioFileClip, concatenate_videoclips

    def _build_clip(img_path, audio):
        return ImageClip(img_path).with_duration(audio.duration).with_audio(audio)

# ── Constants ─────────────────────────────────────────────────────────────────
VIDEO_DIR   = "videos"
VIDEO_W     = 1920
VIDEO_H     = 1080
OCI_RED     = (199, 70, 52)
_SEGOE_BOLD = "C:/Windows/Fonts/segoeuib.ttf"
_SEGOE      = "C:/Windows/Fonts/segoeui.ttf"

# ── Visual chrome palette (matches Luna intro style) ──────────────────────────
C_BG        = (12, 14, 28)      # near-black navy background
C_PANEL     = (20, 24, 48)      # dark panel
C_ACCENT    = (82, 130, 255)    # electric blue
C_GOLD      = (255, 196, 48)    # warm gold
C_WHITE     = (240, 245, 255)   # off-white
C_DIM       = (140, 150, 180)   # muted text

# ── Layout heights ────────────────────────────────────────────────────────────
TOP_H = 56    # top bar:    4px accent stripe + 52px branded panel
BOT_H = 100   # bottom bar: 46px label row + 50px author/url row + 4px accent stripe

# ── Luna intro ────────────────────────────────────────────────────────────────
_LUNA_INTRO_TEXT = (
    "I am Luna, part of an AI agent. "
    "Let's start with the first segment of Networking, Security, and Observability office hours. "
    "I will go over assets that were published in the last one week and continue with assets."
)
_LUNA_VOICE = "en-US-AriaNeural"

TOOL_DEFINITION = {
    "name": "create_video",
    "description": (
        "Combine all processed blog articles into a single 1080p MP4 video. "
        "Each article shows its image and plays its audio in sequence."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "articles": {
                "type": "array",
                "description": "Ordered list of articles to include in the video.",
                "items": {
                    "type": "object",
                    "properties": {
                        "image_url":  {"type": "string",  "description": "Blog image URL (or null)."},
                        "audio_path": {"type": "string",  "description": "Path to the generated MP3 file."},
                        "label":      {"type": "string",  "description": "Caption shown at the bottom of the frame."},
                        "author":     {"type": "string",  "description": "Author name for this article (or null if unknown)."},
                        "url":        {"type": "string",  "description": "Original source URL for this article (or null)."},
                        "message":    {"type": "string",  "description": "Optional message text displayed on the OCI closing slide."},
                    },
                    "required": ["audio_path", "label"],
                },
            }
        },
        "required": ["articles"],
    },
}


async def _synth_tts(text: str, path: str):
    await edge_tts.Communicate(text, _LUNA_VOICE).save(path)


def _generate_luna_intro_audio() -> str:
    """TTS-generate the Luna intro. Returns path to a temp MP3 (caller cleans up)."""
    tmp = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False)
    tmp.close()
    asyncio.run(_synth_tts(_LUNA_INTRO_TEXT, tmp.name))
    return tmp.name


def _build_luna_intro_frame() -> Image.Image:
    """Build a 1920×1080 branded intro frame for the Luna office-hours segment."""
    canvas = Image.new("RGB", (VIDEO_W, VIDEO_H), C_BG)
    draw   = ImageDraw.Draw(canvas)

    # Subtle grid (tech aesthetic)
    for x in range(0, VIDEO_W, 60):
        draw.line([(x, 0), (x, VIDEO_H)], fill=(20, 24, 48), width=1)
    for y in range(0, VIDEO_H, 60):
        draw.line([(0, y), (VIDEO_W, y)], fill=(20, 24, 48), width=1)

    content_top = TOP_H
    content_bot = VIDEO_H - BOT_H
    mid_y       = (content_top + content_bot) // 2

    # ── Office-hours title ────────────────────────────────────────────────────
    draw.text(
        (VIDEO_W // 2, mid_y - 220),
        "Networking, Security, and Observability",
        fill=C_GOLD,
        font=_load_font(_SEGOE_BOLD, 64),
        anchor="mm",
    )
    draw.text(
        (VIDEO_W // 2, mid_y - 140),
        "Office Hours  |  Weekly Blog Roundup",
        fill=C_ACCENT,
        font=_load_font(_SEGOE, 44),
        anchor="mm",
    )

    # Separator line
    draw.line(
        [(VIDEO_W // 2 - 500, mid_y - 90), (VIDEO_W // 2 + 500, mid_y - 90)],
        fill=C_ACCENT, width=2,
    )

    # ── Luna identifier ───────────────────────────────────────────────────────
    draw.text(
        (VIDEO_W // 2, mid_y),
        "LUNA",
        fill=C_WHITE,
        font=_load_font(_SEGOE_BOLD, 120),
        anchor="mm",
    )
    draw.text(
        (VIDEO_W // 2, mid_y + 90),
        "AI Agent  |  Blog Announcements",
        fill=C_DIM,
        font=_load_font(_SEGOE, 36),
        anchor="mm",
    )

    _draw_top_bar(draw)
    _draw_bottom_bar(
        draw,
        "Networking, Security & Observability  |  Office Hours",
        author=None,
        url=None,
    )
    return canvas


def create_video(articles: list) -> dict:
    """Build a single MP4 from all articles. Returns {"video_path": "..."}."""
    section("create_video")
    log("video", f"Number of articles received: {len(articles)}")
    for i, art in enumerate(articles):
        log("video", f"  Article[{i}]:", {
            "label":      art.get("label", "(none)"),
            "image_url":  art.get("image_url") or "(none)",
            "audio_path": art.get("audio_path", "(none)"),
            "author":     art.get("author") or "(none)",
            "url":        art.get("url") or "(none)",
        })
    if not articles:
        log("video", "Empty articles list — returning error.")
        return {"error": "No articles provided."}

    # ── Prepare output directory and filename ─────────────────────────────────
    os.makedirs(VIDEO_DIR, exist_ok=True)
    ts          = datetime.now().strftime("%Y_%m_%d")
    output_path = os.path.join(VIDEO_DIR, f"{ts}_blog_updates.mp4")
    log("video", f"Output directory : {VIDEO_DIR} (created if missing)")
    log("video", f"Output filename  : {output_path}")
    log("video", f"Video resolution : {VIDEO_W}x{VIDEO_H}")
    log("video", f"FPS              : 1  (static images encode much faster at fps=1)")

    clips      = []
    tmp_imgs   = []
    tmp_audios = []   # intro audio temp files to clean up

    # ── Luna intro clip (always prepended) ───────────────────────────────────
    print("  [video] Generating Luna intro clip ...")
    log("video", "Generating Luna intro audio + frame ...")
    intro_mp3 = _generate_luna_intro_audio()
    tmp_audios.append(intro_mp3)

    intro_frame = _build_luna_intro_frame()
    intro_png   = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    intro_frame.save(intro_png.name)
    intro_png.close()
    tmp_imgs.append(intro_png.name)

    intro_audio = AudioFileClip(intro_mp3)
    intro_clip  = _build_clip(intro_png.name, intro_audio)
    clips.append(intro_clip)
    log("video", f"Luna intro clip ready — duration: {intro_clip.duration:.2f}s")
    print(f"  [video] Luna intro ready ({intro_clip.duration:.1f}s)")

    # ── Build one clip per article ────────────────────────────────────────────
    for i, art in enumerate(articles):
        section(f"Building clip {i+1}/{len(articles)}: {art.get('label', '')}")
        log("video", f"Article {i+1} — image_url : {art.get('image_url') or '(none — will use OCI fallback)'}")
        log("video", f"Article {i+1} — audio_path: {art.get('audio_path')}")
        log("video", f"Article {i+1} — label     : {art.get('label', '')}")
        log("video", f"Article {i+1} — author    : {art.get('author') or '(none)'}")
        log("video", f"Article {i+1} — url       : {art.get('url') or '(none)'}")

        # Build the 1920×1080 frame image
        log("video", f"Building 1920×1080 frame for article {i+1} ...")
        frame = _build_frame(
            art.get("image_url"),
            art.get("label", ""),
            art.get("message", ""),
            art.get("author"),
            art.get("url"),
        )
        log("video", f"Frame built — size: {frame.size}, mode: {frame.mode}")

        # Save frame to a temp PNG (moviepy needs a file path)
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        frame.save(tmp.name)
        tmp.close()
        tmp_imgs.append(tmp.name)
        log("video", f"Frame saved to temp PNG: {tmp.name}")

        # Load audio
        log("video", f"Loading AudioFileClip from: {art['audio_path']}")
        audio = AudioFileClip(art["audio_path"])
        log("video", f"Audio loaded — duration: {audio.duration:.2f}s  fps: {audio.fps}")

        # Build clip (image shown for duration of the audio)
        log("video", f"Building ImageClip — will hold for {audio.duration:.2f}s")
        clip = _build_clip(tmp.name, audio)
        clips.append(clip)
        log("video", f"Clip {i+1} ready — duration: {clip.duration:.2f}s")

    # ── Concatenate all clips ─────────────────────────────────────────────────
    section("Concatenating and encoding video")
    log("video", f"Concatenating {len(clips)} clip(s) with method='compose' ...")
    log("video", "  method='compose' means clips can have different sizes (safer than 'chain')")
    total_duration = sum(c.duration for c in clips)
    log("video", f"  Expected total video duration: {total_duration:.2f}s")

    try:
        print(f"  [video] Concatenating {len(clips)} clip(s) ...")
        final = concatenate_videoclips(clips, method="compose")
        log("video", f"concatenate_videoclips() done — final duration: {final.duration:.2f}s")

        log("video", f"Calling write_videofile() → {output_path}")
        log("video", "  codec=libx264, audio_codec=aac, fps=1, logger=None (suppress moviepy spam)")

        final.write_videofile(
            output_path,
            fps=1,
            codec="libx264",
            audio_codec="aac",
            logger=None,
        )

        # Report file size
        if os.path.exists(output_path):
            file_size = os.path.getsize(output_path)
            log("video", f"Video file written successfully!")
            log("video", f"  Path      : {output_path}")
            log("video", f"  File size : {file_size:,} bytes  ({file_size / (1024*1024):.2f} MB)")
            log("video", f"  Duration  : {total_duration:.1f}s")

        print(f"  [video] Saved → {output_path}")
        result = {"video_path": output_path}
        log("video", "Returning result:", result)
        return result

    except Exception as e:
        log("video", f"Video creation failed with exception: {e}")
        return {"error": str(e)}
    finally:
        cleanup = tmp_imgs + tmp_audios
        log("video", f"Cleaning up {len(cleanup)} temp file(s) ...")
        for p in cleanup:
            try:
                os.unlink(p)
                log("video", f"  Deleted: {p}")
            except OSError as e:
                log("video", f"  Could not delete {p}: {e}")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _load_font(path, size):
    log("video", f"  Loading font: {path} at size {size}")
    try:
        font = ImageFont.truetype(path, size)
        log("video", "  Font loaded successfully.")
        return font
    except Exception as e:
        log("video", f"  Font load failed ({e}) — using PIL default font.")
        return ImageFont.load_default()


def _wrap_text(text, font, max_width):
    """Wrap text into lines that fit within max_width pixels."""
    _dummy_draw = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    words   = text.split()
    lines   = []
    current = []
    for word in words:
        test = " ".join(current + [word])
        bbox = _dummy_draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] > max_width and current:
            lines.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        lines.append(" ".join(current))
    return lines


def _truncate_url(url: str, max_chars: int = 72) -> str:
    """Shorten a URL for display while keeping it recognisable."""
    if not url or len(url) <= max_chars:
        return url or ""
    parsed   = urlparse(url)
    domain   = f"{parsed.scheme}://{parsed.netloc}"
    parts    = [p for p in parsed.path.split("/") if p]
    if parts:
        candidate = f"{domain}/\u2026/{parts[-1]}"   # …
        if len(candidate) <= max_chars:
            return candidate
    return domain + "/\u2026"


def _draw_top_bar(draw: ImageDraw.ImageDraw):
    """Render the branded top bar over the canvas."""
    # Accent stripe at very top
    draw.rectangle([(0, 0), (VIDEO_W, 4)], fill=C_ACCENT)
    # Dark panel
    draw.rectangle([(0, 4), (VIDEO_W, TOP_H)], fill=C_PANEL)
    # Branding badge (left)
    draw.rounded_rectangle([(14, 10), (600, TOP_H - 8)], radius=5, fill=C_ACCENT)
    draw.text(
        (24, TOP_H // 2 + 2),
        "A-TEAM  |  OCI BLOG UPDATES",
        fill=C_WHITE,
        font=_load_font(_SEGOE_BOLD, 22),
        anchor="lm",
    )
    # Date (right)
    ts = datetime.now().strftime("%B %d, %Y")
    draw.text(
        (VIDEO_W - 20, TOP_H // 2 + 2),
        ts,
        fill=C_DIM,
        font=_load_font(_SEGOE, 22),
        anchor="rm",
    )


def _draw_bottom_bar(draw: ImageDraw.ImageDraw, label: str,
                     author: str = None, url: str = None):
    """Render the bottom info bar with label, author, and source link."""
    bar_y = VIDEO_H - BOT_H   # 980

    # Dark panel
    draw.rectangle([(0, bar_y), (VIDEO_W, VIDEO_H)], fill=C_PANEL)
    # Left accent strip
    draw.rectangle([(0, bar_y), (5, VIDEO_H)], fill=C_ACCENT)
    # Bottom accent stripe
    draw.rectangle([(0, VIDEO_H - 4), (VIDEO_W, VIDEO_H)], fill=C_ACCENT)

    # ── Row 1: label ──────────────────────────────────────────────────────────
    row1_center_y = bar_y + 23
    if label:
        draw.text(
            (20, row1_center_y),
            label,
            fill=C_WHITE,
            font=_load_font(_SEGOE_BOLD, 26),
            anchor="lm",
        )

    # ── Thin separator line ────────────────────────────────────────────────────
    sep_y = bar_y + 46
    draw.line([(8, sep_y), (VIDEO_W - 8, sep_y)], fill=(38, 44, 80), width=1)

    # ── Row 2: author (left) + URL (right) ────────────────────────────────────
    row2_center_y = sep_y + 24

    if author:
        draw.text(
            (20, row2_center_y),
            f"\u25cf  {author}",   # ● Author Name
            fill=C_GOLD,
            font=_load_font(_SEGOE_BOLD, 22),
            anchor="lm",
        )

    if url:
        url_display = _truncate_url(url)
        draw.text(
            (VIDEO_W - 20, row2_center_y),
            f"\u29bf  {url_display}",   # ⦿ link icon
            fill=C_ACCENT,
            font=_load_font(_SEGOE, 22),
            anchor="rm",
        )
    elif not author:
        # Neither author nor url — show a subtle "no metadata" note
        draw.text(
            (20, row2_center_y),
            "A-Team  |  Oracle Cloud Infrastructure",
            fill=C_DIM,
            font=_load_font(_SEGOE, 22),
            anchor="lm",
        )


def _draw_oci_content(draw: ImageDraw.ImageDraw, message: str = ""):
    """Fill the content area (between top/bottom bars) with OCI red branding."""
    content_top = TOP_H
    content_bot = VIDEO_H - BOT_H
    content_h   = content_bot - content_top
    mid_y       = content_top + content_h // 2

    draw.rectangle([(0, content_top), (VIDEO_W, content_bot)], fill=(199, 70, 52))

    def _center(text, font, y):
        bbox = draw.textbbox((0, 0), text, font=font)
        x    = (VIDEO_W - (bbox[2] - bbox[0])) // 2
        draw.text((x, y), text, fill=(255, 255, 255), font=font)

    if message:
        _center("Oracle Cloud Infrastructure", _load_font(_SEGOE_BOLD, 110), mid_y - 200)
        _center("oracle.com/cloud",            _load_font(_SEGOE, 48),       mid_y - 60)

        panel_top    = mid_y - 10
        panel_bottom = mid_y + 200
        draw.rectangle([(80, panel_top), (VIDEO_W - 80, panel_bottom)], fill=(100, 24, 16))

        font_msg = _load_font(_SEGOE, 42)
        lines    = _wrap_text(message, font_msg, VIDEO_W - 220)
        msg_y    = panel_top + 30
        for line in lines:
            bbox  = draw.textbbox((0, 0), line, font=font_msg)
            x     = (VIDEO_W - (bbox[2] - bbox[0])) // 2
            draw.text((x, msg_y), line, fill=(255, 235, 180), font=font_msg)
            msg_y += 58
        log("video", f"  Closing message drawn on OCI slide ({len(lines)} line(s)).")
    else:
        _center("Oracle Cloud Infrastructure", _load_font(_SEGOE_BOLD, 110), mid_y - 90)
        _center("oracle.com/cloud",            _load_font(_SEGOE, 48),       mid_y + 50)

    log("video", "  OCI content area drawn.")


# ── Frame builder ─────────────────────────────────────────────────────────────

def _build_frame(image_url: str, label: str, message: str = "",
                 author: str = None, url: str = None) -> Image.Image:
    """
    Build a 1920×1080 frame with:
      - Branded top bar (A-Team | OCI, date)
      - Blog image (or OCI red fallback) in the content area
      - Bottom bar with label, author name, and source URL
    """
    log("video", f"  _build_frame() — image_url: {image_url or '(none)'}, label: '{label}', "
                 f"author: '{author or ''}', url: '{(url or '')[:60]}'")

    # ── Base canvas ───────────────────────────────────────────────────────────
    canvas = Image.new("RGB", (VIDEO_W, VIDEO_H), C_BG)
    draw   = ImageDraw.Draw(canvas)

    img_area_h = VIDEO_H - TOP_H - BOT_H   # 924 px

    # ── Content area: blog image or OCI fallback ──────────────────────────────
    img = None
    if image_url:
        log("video", f"  Downloading image from: {image_url}")
        try:
            resp = curl_requests.get(image_url, impersonate="chrome120", timeout=10)
            resp.raise_for_status()
            log("video", f"  Image download OK — status: {resp.status_code}, size: {len(resp.content):,} bytes")
            img = Image.open(BytesIO(resp.content)).convert("RGB")
            log("video", f"  PIL image opened — size: {img.size}, mode: {img.mode}")
        except Exception as e:
            log("video", f"  Image download failed: {e} — will use OCI fallback.")
            print(f"  [video] Image fetch failed ({e}), using OCI fallback.")

    if img:
        log("video", f"  Resizing image to fit within {VIDEO_W}×{img_area_h} ...")
        img.thumbnail((VIDEO_W, img_area_h), Image.LANCZOS)
        paste_x = (VIDEO_W - img.width) // 2
        paste_y = TOP_H + (img_area_h - img.height) // 2
        canvas.paste(img, (paste_x, paste_y))
        log("video", f"  Image pasted at ({paste_x}, {paste_y}), final size: {img.size}")
    else:
        log("video", "  No image — drawing OCI fallback content area.")
        _draw_oci_content(draw, message)

    # ── Overlay chrome: top bar + bottom bar ──────────────────────────────────
    _draw_top_bar(draw)
    _draw_bottom_bar(draw, label, author, url)

    log("video", f"  Frame complete — {canvas.size}, mode: {canvas.mode}")
    return canvas
