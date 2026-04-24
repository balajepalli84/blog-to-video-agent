# Blog to Video Agent

An AI agent that reads blog posts and YouTube videos, generates spoken summaries, and assembles them into a branded 1920×1080 MP4 video for team office hours.

## What it does

For each URL you provide, the agent:
1. **Fetches** the article text and featured image (or YouTube transcript and thumbnail)
2. **Summarizes** it in 2 spoken sentences, mentioning the author
3. **Generates audio** via Microsoft Neural TTS (Aria voice)
4. **Adds a transition phrase** bridging to the next item
5. **Appends a closing slide** directing viewers to the Confluence page

The final MP4 includes:
- A branded Luna intro slide
- One clip per article (image + audio duration)
- Top bar: team branding + date
- Bottom bar: article label, author name, source URL

## Project structure

```
├── main.py               # Entry point — collects URLs, calls agent.run()
├── agent.py              # Agentic loop — sends tool calls to the LLM, executes results
├── debug.py              # Optional verbose logging (DEBUG/STEP flags)
├── requirements.txt      # Python dependencies
├── .env.example          # API key template
├── urls.txt              # Sample URLs file (optional input)
└── tools/
    ├── __init__.py           # Registers all tools + dispatch map
    ├── fetch_tool.py         # Scrapes blog articles (curl_cffi + BeautifulSoup + readability)
    ├── youtube_fetch_tool.py # Fetches YouTube transcripts (youtube-transcript-api / yt-dlp)
    ├── summarize_tool.py     # 2-sentence summary via LLM
    ├── audio_tool.py         # TTS to MP3 via edge-tts
    └── video_tool.py         # Assembles MP4 via moviepy + Pillow
```

## Requirements

- Python 3.11+
- [FFmpeg](https://ffmpeg.org/download.html) — required by moviepy for video encoding. Must be on your PATH.
- An Anthropic API key

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Add your API key
cp .env.example .env
# Edit .env and set ANTHROPIC_API_KEY=your_key_here
```

## Usage

**Interactive mode** — paste URLs at the prompt:
```bash
python main.py
```

**File mode** — pass a text file of URLs:
```bash
python main.py urls.txt
```

**URL format** — one URL per line. For YouTube, add the presenter's name after `|`:
```
https://www.example.com/blog/some-post
https://youtu.be/abc123 | Jane Smith
```

The generated MP4 is saved to `videos/YYYY_MM_DD_blog_updates.mp4`.

## Debug mode

Open `debug.py` and set:
```python
DEBUG = True   # verbose logs at every step
STEP  = True   # pause between each step (requires DEBUG=True)
```

## Dependencies

| Package | Purpose |
|---|---|
| `anthropic` | LLM API (agent + summarizer) |
| `curl-cffi` | HTTP with Chrome impersonation (bypasses WAF checks) |
| `beautifulsoup4` | HTML parsing |
| `readability-lxml` | Main article body extraction |
| `youtube-transcript-api` | YouTube captions |
| `yt-dlp` | YouTube fallback (title + description) |
| `edge-tts` | Microsoft Neural TTS |
| `moviepy` + `imageio-ffmpeg` | Video assembly |
| `Pillow` | Frame rendering |
| `python-dotenv` | `.env` file loading |

## Notes

- Blog fetch uses `curl_cffi` with `impersonate="chrome120"` to handle sites that block scrapers.
- YouTube transcript fetch tries the official captions API first, then falls back to yt-dlp description.
- If an image cannot be fetched, the clip uses a branded red fallback slide.
- The `videos/` folder and all `.mp3` temp files are excluded from git.
