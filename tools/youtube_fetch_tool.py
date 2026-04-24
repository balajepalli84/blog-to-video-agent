"""
Tool: youtube_fetch_article
Handles YouTube URLs by pulling the real video transcript via youtube-transcript-api.
Also extracts the video thumbnail and channel name from page meta tags.
Falls back gracefully if captions are disabled or unavailable.
"""

import json
import re
from urllib.parse import urlparse, parse_qs

from curl_cffi import requests as curl_requests
from bs4 import BeautifulSoup
from youtube_transcript_api import YouTubeTranscriptApi, NoTranscriptFound, TranscriptsDisabled
import yt_dlp

from debug import log, section   # ← debug helpers

TOOL_DEFINITION = {
    "name": "youtube_fetch_article",
    "description": (
        "Fetch a YouTube video URL. Extracts the real video transcript (captions), "
        "thumbnail image, and channel name. Use this instead of fetch_article for "
        "any youtube.com or youtu.be URLs."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "The YouTube video URL to fetch.",
            },
            "author": {
                "type": "string",
                "description": (
                    "Optional. Author/presenter name provided by the user. "
                    "If supplied, use this instead of the auto-detected channel name."
                ),
            },
        },
        "required": ["url"],
    },
}


def youtube_fetch_article(url: str, author: str = None) -> dict:
    """
    Fetch YouTube video content.
    Returns dict with text (transcript), image_url (thumbnail), author (channel).
    If author is provided by the caller, it takes priority over auto-detection.
    """
    section(f"youtube_fetch_article: {url}")
    log("youtube", f"URL received: {url}")
    log("youtube", f"Author argument passed in: {author or '(none — will auto-detect)'}")

    # ── Extract video ID ──────────────────────────────────────────────────────
    log("youtube", "Extracting video ID from URL ...")
    video_id = _extract_video_id(url)
    if not video_id:
        log("youtube", "Could not extract video ID — returning error.")
        return {"error": f"Could not extract a YouTube video ID from: {url}"}

    log("youtube", f"Extracted video ID: {video_id}")
    print(f"  [youtube] Video ID: {video_id}")

    # ── Tier 1: transcript via youtube-transcript-api ─────────────────────────
    log("youtube", "Tier 1: Attempting transcript fetch via youtube-transcript-api ...")
    log("youtube", "  This uses the official CC/subtitle data embedded in the YouTube page.")
    text = _get_transcript(video_id)

    if text:
        log("youtube", f"Tier 1 SUCCESS — transcript length: {len(text)} chars")
        log("youtube", "Transcript preview (first 300 chars):", text[:300])
        print(f"  [youtube] Transcript: {len(text)} chars")

        log("youtube", "Now fetching thumbnail + channel from page HTML ...")
        image_url, detected_author = _get_metadata(url)
        log("youtube", f"Metadata result — thumbnail: {image_url or '(none)'}, "
                       f"detected_author: {detected_author or '(none)'}")
    else:
        log("youtube", "Tier 1 FAILED (no captions). Falling back to Tier 2: yt-dlp ...")
        print(f"  [youtube] No captions — falling back to yt-dlp description ...")
        log("youtube", "  yt-dlp extracts title + description without downloading the video.")

        text, image_url, detected_author = _get_yt_dlp_info(url)
        log("youtube", f"yt-dlp result — text: {len(text) if text else 0} chars, "
                       f"thumbnail: {image_url or '(none)'}, channel: {detected_author or '(none)'}")

        if not text:
            log("youtube", "yt-dlp also failed — returning error.")
            return {"error": "No transcript or description available for this video."}

        log("youtube", "yt-dlp description preview (first 300 chars):", text[:300])
        print(f"  [youtube] yt-dlp description: {len(text)} chars")

    # ── Author resolution ──────────────────────────────────────────────────────
    log("youtube", "Resolving final author ...")
    log("youtube", f"  User-provided author : {author or '(not provided)'}")
    log("youtube", f"  Auto-detected author : {detected_author or '(not detected)'}")
    log("youtube", "  Rule: user-provided always wins over auto-detected.")

    final_author = author.strip() if author and author.strip() else detected_author
    log("youtube", f"  Final author chosen  : {final_author or 'unknown'} "
                   f"({'provided' if author else 'detected'})")
    print(f"  [youtube] Author={final_author or 'unknown'} ({'provided' if author else 'detected'})  thumbnail={'yes' if image_url else 'no'}")

    # ── Build and return result ───────────────────────────────────────────────
    result = {
        "url":       url,
        "image_url": image_url,
        "author":    final_author,
        "text":      text[:8000],
    }
    log("youtube", f"Returning result (text truncated to 8000 chars, actual: {len(text)} chars).")
    log("youtube", "Final result (text omitted):", {k: v for k, v in result.items() if k != "text"})
    return result


# ── Private helpers ───────────────────────────────────────────────────────────

def _extract_video_id(url: str) -> str | None:
    """Support youtube.com/watch?v=, youtu.be/, and /embed/ formats."""
    parsed = urlparse(url)
    log("youtube", f"  Parsed URL — hostname: {parsed.hostname}, path: {parsed.path}, query: {parsed.query}")

    if parsed.hostname in ("youtu.be",):
        vid = parsed.path.lstrip("/").split("?")[0] or None
        log("youtube", f"  youtu.be short URL → video ID: {vid}")
        return vid

    if parsed.hostname in ("www.youtube.com", "youtube.com"):
        if parsed.path == "/watch":
            vid = parse_qs(parsed.query).get("v", [None])[0]
            log("youtube", f"  youtube.com/watch?v= → video ID: {vid}")
            return vid
        if parsed.path.startswith(("/embed/", "/v/")):
            vid = parsed.path.split("/")[2] or None
            log("youtube", f"  embed/v URL → video ID: {vid}")
            return vid

    log("youtube", "  URL did not match any known YouTube format.")
    return None


def _get_transcript(video_id: str) -> str | None:
    """Fetch transcript. Supports both youtube-transcript-api >= 0.6 and older."""

    def _join(entries):
        return " ".join(e["text"] for e in entries)

    # ── New API (>= 0.6.0): instance-based ───────────────────────────────────
    log("youtube", "  Trying new API (>= 0.6.0): YouTubeTranscriptApi().fetch(video_id, languages=['en'])")
    try:
        api     = YouTubeTranscriptApi()
        entries = api.fetch(video_id, languages=["en"])
        text    = _join(entries)
        log("youtube", f"  New API fetch() succeeded — {len(entries)} transcript segments, {len(text)} chars.")
        return text
    except (NoTranscriptFound, TranscriptsDisabled):
        log("youtube", "  NoTranscriptFound or TranscriptsDisabled (new API, English).")
        pass
    except AttributeError:
        log("youtube", "  AttributeError — old API installed, skipping new API.")
        pass   # old API — fall through
    except Exception as e:
        log("youtube", f"  New API fetch() error: {e}")
        print(f"  [youtube] Transcript error: {e}")

    # Try any language with new API
    log("youtube", "  Trying new API: list all transcripts, then find_a_translation(['en']) ...")
    try:
        api  = YouTubeTranscriptApi()
        tl   = api.list(video_id)
        t    = tl.find_a_translation(["en"])
        text = _join(t.fetch())
        log("youtube", f"  Translated transcript succeeded — {len(text)} chars.")
        return text
    except Exception as e:
        log("youtube", f"  Translation attempt failed: {e}")
        pass

    # ── Old API (< 0.6.0): class-method based ────────────────────────────────
    log("youtube", "  Trying old API (< 0.6.0): YouTubeTranscriptApi.get_transcript(video_id, languages=['en'])")
    try:
        entries = YouTubeTranscriptApi.get_transcript(video_id, languages=["en"])
        text    = _join(entries)
        log("youtube", f"  Old API get_transcript() succeeded — {len(text)} chars.")
        return text
    except (NoTranscriptFound, TranscriptsDisabled):
        log("youtube", "  NoTranscriptFound or TranscriptsDisabled (old API, English).")
        pass
    except Exception:
        pass

    log("youtube", "  Trying old API: list_transcripts → find_a_translation(['en']) ...")
    try:
        tl   = YouTubeTranscriptApi.list_transcripts(video_id)
        t    = tl.find_a_translation(["en"])
        text = _join(t.fetch())
        log("youtube", f"  Old API translation succeeded — {len(text)} chars.")
        return text
    except Exception as e:
        log("youtube", f"  All transcript attempts exhausted: {e}")
        print(f"  [youtube] No transcript available: {e}")

    return None


def _get_metadata(url: str) -> tuple[str | None, str | None]:
    """Fetch page HTML to extract og:image and channel name."""
    image_url = None
    author    = None

    log("youtube", f"  Fetching YouTube page HTML to extract thumbnail + channel name: {url}")
    try:
        resp = curl_requests.get(url, impersonate="chrome120", timeout=15)
        log("youtube", f"  Page HTML fetched — status: {resp.status_code}, size: {len(resp.content)} bytes")
        soup = BeautifulSoup(resp.text, "html.parser")

        # Thumbnail
        og = soup.find("meta", property="og:image")
        if og and og.get("content"):
            image_url = og["content"]
            log("youtube", f"  Thumbnail found via og:image: {image_url}")

        # Channel name — try JSON-LD first (most reliable)
        log("youtube", "  Looking for channel name in JSON-LD <script> blocks ...")
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data  = json.loads(script.string or "")
                items = data if isinstance(data, list) else [data]
                for item in items:
                    if item.get("@type") == "VideoObject":
                        actor = item.get("actor") or item.get("author") or {}
                        if isinstance(actor, list):
                            actor = actor[0]
                        name = actor.get("name", "").strip()
                        if name:
                            author = name
                            log("youtube", f"  Channel found via JSON-LD VideoObject: {author}")
                            break
            except Exception:
                continue

        # Fallback: <meta itemprop="author">
        if not author:
            tag = soup.find("meta", attrs={"itemprop": "author"})
            if tag and tag.get("content"):
                author = tag["content"].strip()
                log("youtube", f"  Channel found via <meta itemprop='author'>: {author}")

        # Fallback: channel link text
        if not author:
            tag = soup.find("link", attrs={"itemprop": "name"})
            if tag and tag.get("content"):
                author = tag["content"].strip()
                log("youtube", f"  Channel found via <link itemprop='name'>: {author}")

        if not author:
            log("youtube", "  Channel name not found by any HTML method.")

    except Exception as e:
        log("youtube", f"  Metadata fetch exception: {e}")
        print(f"  [youtube] Metadata fetch error: {e}")

    return image_url, author


def _get_yt_dlp_info(url: str) -> tuple[str | None, str | None, str | None]:
    """
    Use yt-dlp (no download) to get title, description, thumbnail, and channel.
    Returns (text, image_url, author).
    """
    log("youtube", f"  Calling yt-dlp.extract_info() with download=False for: {url}")
    ydl_opts = {
        "quiet":         True,
        "no_warnings":   True,
        "skip_download": True,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

        log("youtube", "  yt-dlp info keys returned:", list(info.keys()) if info else [])

        title       = info.get("title", "")
        description = info.get("description", "") or ""
        channel     = info.get("channel") or info.get("uploader") or None
        thumbnail   = info.get("thumbnail") or None

        log("youtube", f"  yt-dlp extracted — title: '{title[:60]}'")
        log("youtube", f"  yt-dlp extracted — channel: {channel}")
        log("youtube", f"  yt-dlp extracted — thumbnail: {thumbnail or '(none)'}")
        log("youtube", f"  yt-dlp extracted — description length: {len(description)} chars")

        # Combine title + description as the text source
        text = f"{title}\n\n{description}".strip()
        log("youtube", f"  Combined text (title + description): {len(text)} chars")
        return (text[:8000] if text else None), thumbnail, channel

    except Exception as e:
        log("youtube", f"  yt-dlp error: {e}")
        print(f"  [youtube] yt-dlp error: {e}")
        return None, None, None


# ── Helper exposed for agent routing ─────────────────────────────────────────

def is_youtube_url(url: str) -> bool:
    """Return True if url is a YouTube link."""
    return bool(re.search(r"(youtube\.com|youtu\.be)", url, re.IGNORECASE))
