"""
Tool: fetch_article
Fetches a blog post URL and extracts article text, featured image, and author.
"""

import time
from curl_cffi import requests as curl_requests
from bs4 import BeautifulSoup
from readability import Document
from urllib.parse import urljoin
import json
import re

from debug import log, section   # ← debug helpers

MAX_RETRIES  = 3
RETRY_DELAY  = 3   # seconds

TOOL_DEFINITION = {
    "name": "fetch_article",
    "description": (
        "Fetch a blog post URL and extract the article text, "
        "featured image URL, and author name."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "The full blog post URL to fetch.",
            }
        },
        "required": ["url"],
    },
}


def fetch_article(url: str) -> dict:
    """Fetch article from URL. Returns dict with text, image_url, author, or error."""
    section(f"fetch_article: {url}")
    log("fetch", f"Starting fetch for URL: {url}")
    log("fetch", f"Strategy: curl_cffi with impersonate='chrome120' (bypasses WAF/bot checks)")
    log("fetch", f"Max retries: {MAX_RETRIES}, retry delay: {RETRY_DELAY}s")

    resp = None
    for attempt in range(1, MAX_RETRIES + 1):
        log("fetch", f"Attempt {attempt}/{MAX_RETRIES} — sending GET request ...")
        try:
            resp = curl_requests.get(url, impersonate="chrome120", timeout=15)
            log("fetch", f"HTTP response received",
                {"status_code": resp.status_code,
                 "content_type": resp.headers.get("content-type", "unknown"),
                 "response_length_bytes": len(resp.content)})
            resp.raise_for_status()
            log("fetch", "raise_for_status() passed — request successful.")
            break
        except Exception as e:
            log("fetch", f"Attempt {attempt} failed: {e}")
            if attempt < MAX_RETRIES:
                print(f"  [fetch] Attempt {attempt} failed — retrying in {RETRY_DELAY}s ...")
                log("fetch", f"Sleeping {RETRY_DELAY}s before retry ...")
                time.sleep(RETRY_DELAY)
            else:
                log("fetch", f"All {MAX_RETRIES} attempts failed. Returning error.")
                return {"error": f"Failed after {MAX_RETRIES} attempts: {e}"}

    # ── Parse HTML ────────────────────────────────────────────────────────────
    log("fetch", "Parsing HTML with BeautifulSoup ...")
    soup = BeautifulSoup(resp.text, "html.parser")
    log("fetch", f"HTML parsed. Total tags found: {len(soup.find_all())}")

    # ── Extract image ─────────────────────────────────────────────────────────
    log("fetch", "Extracting featured image URL ...")
    image_url = _extract_image(soup, url)
    log("fetch", f"Image URL result: {image_url or '(none found)'}")

    # ── Extract author ────────────────────────────────────────────────────────
    log("fetch", "Extracting author name ...")
    author = _extract_author(soup)
    log("fetch", f"Author result: {author or '(none found)'}")

    # ── Extract article text ──────────────────────────────────────────────────
    log("fetch", "Extracting article body text via readability-lxml ...")
    text = _extract_text(resp.text)
    log("fetch", f"Extracted text length: {len(text)} chars")
    log("fetch", "Text preview (first 300 chars):", text[:300])

    # ── Final result ──────────────────────────────────────────────────────────
    result = {
        "url":       url,
        "image_url": image_url,
        "author":    author,
        "text":      text[:8000],   # truncate to keep tokens manageable
    }
    log("fetch", f"Returning result (text truncated to 8000 chars). Final dict keys: {list(result.keys())}")
    log("fetch", "Final result (text omitted for readability):", {
        k: v for k, v in result.items() if k != "text"
    })
    print(f"  [fetch] OK — author={author or 'unknown'}  image={'yes' if image_url else 'no'}")
    return result


# ── Private helpers ───────────────────────────────────────────────────────────

def _extract_image(soup, base_url):
    # Try og:image and twitter:image meta tags first (most reliable)
    for attr, val in [("property", "og:image"), ("name", "twitter:image")]:
        tag = soup.find("meta", attrs={attr: val})
        if tag and tag.get("content", "").strip():
            log("fetch", f"  Image found via meta tag [{attr}='{val}']:", tag["content"].strip())
            return tag["content"].strip()

    # Fall back: first meaningful <img> tag in the page
    log("fetch", "  No og/twitter image meta tag found — scanning <img> tags ...")
    img_count = 0
    for img in soup.find_all("img"):
        img_count += 1
        src = img.get("data-src") or img.get("src") or ""
        if not src or src.startswith("data:"):
            continue
        w = img.get("width")
        if w and str(w).isdigit() and int(w) < 100:
            log("fetch", f"  Skipping tiny img (width={w}): {src[:60]}")
            continue
        full_src = src if src.startswith("http") else urljoin(base_url, src)
        log("fetch", f"  Image found via <img> tag (scanned {img_count} imgs): {full_src}")
        return full_src

    log("fetch", f"  No usable image found after scanning {img_count} <img> tags.")
    return None


def _extract_author(soup):
    # 1) Meta tags
    for attr, val in [("name", "author"), ("property", "article:author")]:
        tag = soup.find("meta", attrs={attr: val})
        if tag and tag.get("content", "").strip():
            log("fetch", f"  Author found via meta tag [{attr}='{val}']:", tag["content"].strip())
            return tag["content"].strip()

    # 2) JSON-LD structured data
    log("fetch", "  No author meta tag — trying JSON-LD structured data ...")
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data  = json.loads(script.string or "")
            items = data if isinstance(data, list) else [data]
            for item in items:
                author = item.get("author")
                if isinstance(author, dict):
                    name = author.get("name", "").strip()
                    if name:
                        log("fetch", f"  Author found via JSON-LD (dict):", name)
                        return name
                elif isinstance(author, list) and author:
                    name = author[0].get("name", "").strip()
                    if name:
                        log("fetch", f"  Author found via JSON-LD (list):", name)
                        return name
                elif isinstance(author, str) and author.strip():
                    log("fetch", f"  Author found via JSON-LD (string):", author.strip())
                    return author.strip()
        except Exception:
            continue

    # 3) CSS selectors for common byline patterns
    log("fetch", "  No JSON-LD author — trying CSS byline selectors ...")
    for sel in ["[class*='author']", "[class*='byline']", "[rel='author']", "[itemprop='author']"]:
        tag = soup.select_one(sel)
        if tag:
            text = re.sub(r"^(by|author[:\s])\s*", "", tag.get_text(strip=True), flags=re.IGNORECASE).strip()
            if text and len(text) < 80:
                log("fetch", f"  Author found via CSS selector '{sel}':", text)
                return text

    log("fetch", "  Author not found by any method.")
    return None


def _extract_text(html):
    log("fetch", "  Trying readability-lxml to extract main article body ...")
    try:
        doc  = Document(html)
        soup = BeautifulSoup(doc.summary(), "html.parser")
        text = soup.get_text(separator=" ", strip=True)
        log("fetch", f"  readability-lxml succeeded — {len(text)} chars extracted.")
        return text
    except Exception as e:
        log("fetch", f"  readability-lxml failed ({e}) — falling back to <p> tag extraction.")
        soup = BeautifulSoup(html, "html.parser")
        paragraphs = soup.find_all("p")
        text = " ".join(p.get_text(strip=True) for p in paragraphs)
        log("fetch", f"  Fallback <p> extraction: found {len(paragraphs)} <p> tags, {len(text)} chars.")
        return text
