"""
agent.py
--------
Claude agent that orchestrates the blog processing pipeline via tool calls.

Flow the agent follows for each URL:
  fetch_article → summarize_article → generate_audio

Then once all articles are processed:
  create_video (all articles combined)
"""

import json
import os

from anthropic import Anthropic
from dotenv import load_dotenv
from tools import ALL_TOOLS, TOOL_MAP
from debug import log, pause, section, DEBUG   # ← debug helpers

# ── ANSI colours (reused from debug.py) ──────────────────────────────────────
_CYAN   = "\033[96m"
_YELLOW = "\033[93m"
_GREEN  = "\033[92m"
_RED    = "\033[91m"
_RESET  = "\033[0m"
_DIM    = "\033[2m"
_BOLD   = "\033[1m"


def _print_outgoing(system_prompt: str, messages: list):
    """Print a clear formatted view of what is being sent to Claude."""
    if not DEBUG:
        return
    bar = "═" * 70
    print(f"\n{_GREEN}{_BOLD}  ╔{bar}╗")
    print(f"  ║  📤  SENDING TO CLAUDE{' ' * 47}║")
    print(f"  ╚{bar}╝{_RESET}")

    # System prompt
    print(f"\n{_BOLD}  ── SYSTEM PROMPT ──────────────────────────────────────────{_RESET}")
    for line in system_prompt.strip().splitlines():
        print(f"{_DIM}  {line}{_RESET}")

    # Each message in history
    print(f"\n{_BOLD}  ── MESSAGES (history so far: {len(messages)} message(s)) ──────────────{_RESET}")
    for i, m in enumerate(messages):
        role    = m["role"].upper()
        content = m["content"]
        colour  = _CYAN if m["role"] == "user" else _YELLOW
        print(f"\n{colour}{_BOLD}  [{i}] {role}{_RESET}")

        if isinstance(content, str):
            for line in content.strip().splitlines():
                print(f"{_DIM}      {line}{_RESET}")

        elif isinstance(content, list):
            for j, block in enumerate(content):
                btype = block.get("type") if isinstance(block, dict) else getattr(block, "type", "?")
                print(f"{colour}      block[{j}] type={btype}{_RESET}")

                if isinstance(block, dict):
                    if btype == "tool_result":
                        print(f"{_DIM}        tool_use_id : {block.get('tool_use_id')}{_RESET}")
                        raw = block.get("content", "")
                        try:
                            parsed = json.loads(raw)
                            preview = json.dumps(parsed, indent=2)[:400]
                        except Exception:
                            preview = str(raw)[:400]
                        for line in preview.splitlines():
                            print(f"{_DIM}        {line}{_RESET}")
                    else:
                        preview = json.dumps(block, default=str)[:300]
                        print(f"{_DIM}        {preview}{_RESET}")
                else:
                    # Pydantic object (tool_use block from previous response)
                    if hasattr(block, "name"):
                        print(f"{_DIM}        name  : {block.name}{_RESET}")
                        print(f"{_DIM}        input : {json.dumps(block.input, default=str)[:200]}{_RESET}")
                    else:
                        print(f"{_DIM}        {str(block)[:300]}{_RESET}")

    print(f"\n{_GREEN}  {'─' * 70}{_RESET}\n")


def _print_incoming(response):
    """Print a clear formatted view of what Claude responded with."""
    if not DEBUG:
        return
    bar = "═" * 70
    print(f"\n{_YELLOW}{_BOLD}  ╔{bar}╗")
    print(f"  ║  📥  CLAUDE RESPONDED{' ' * 48}║")
    print(f"  ╚{bar}╝{_RESET}")

    print(f"\n{_BOLD}  stop_reason : {response.stop_reason}{_RESET}")
    print(f"{_BOLD}  tokens in   : {response.usage.input_tokens}   tokens out: {response.usage.output_tokens}{_RESET}")
    print(f"{_BOLD}  blocks      : {len(response.content)}{_RESET}\n")

    for i, block in enumerate(response.content):
        btype = block.type
        colour = _CYAN if btype == "text" else _YELLOW

        print(f"{colour}{_BOLD}  block[{i}] type={btype}{_RESET}")

        if btype == "text":
            for line in block.text.strip().splitlines():
                print(f"{_DIM}    {line}{_RESET}")

        elif btype == "tool_use":
            print(f"{_DIM}    tool name : {block.name}{_RESET}")
            print(f"{_DIM}    call id   : {block.id}{_RESET}")
            print(f"{_DIM}    arguments : {json.dumps(block.input, indent=2, default=str)[:400]}{_RESET}")

        else:
            print(f"{_DIM}    {str(block)[:300]}{_RESET}")

    print(f"\n{_YELLOW}  {'─' * 70}{_RESET}\n")

load_dotenv()

_client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
MODEL   = "claude-haiku-4-5-20251001"

SYSTEM_PROMPT = """\
You are a blog announcement processor agent. You have 5 tools:

1. fetch_article(url)              — fetch text, image_url, author from a blog/article URL
2. youtube_fetch_article(url)      — fetch transcript, thumbnail, channel from a YouTube URL
3. summarize_article(text, author) — 2-sentence spoken summary mentioning the author
4. generate_audio(text)            — convert summary to MP3, returns audio_path
5. create_video(articles)          — combine everything into one MP4

URL ROUTING RULE — choose the fetch tool based on the URL:
  - URL contains "youtube.com" or "youtu.be" → use youtube_fetch_article
  - All other URLs                            → use fetch_article

AUTHOR RULE:
  - Each URL may have an author name provided by the user (shown in the list below).
  - If an author is provided for a YouTube URL, pass it as the "author" argument to youtube_fetch_article.
  - For blog URLs the author is extracted automatically — no need to pass it.

For each URL, process sequentially:
  [fetch_article OR youtube_fetch_article] → summarize_article → generate_audio

TRANSITION PHRASES — add between items (NOT after the last URL):
  Before calling generate_audio for each URL except the LAST one, append a natural
  transitional sentence to the end of the summary text. Base the phrase on the NEXT URL:
  • Next URL is a blog/article  → append: "In the next blog, we'll cover another great post."
  • Next URL is a YouTube video → append: "In the next video, we'll take a look at something really interesting."
  • Next URL is a tutorial      → append: "In the next tutorial, we'll walk through another topic."
  For the LAST URL: pass only the summary to generate_audio — no transition phrase.

CLOSING SLIDE (required — always do this last):
  After ALL URLs are processed and their audio files are generated, call generate_audio
  ONE MORE TIME with this exact message:
    "You can find more information and links to these assets from the Office Hours
     Confluence page. The link to the Confluence page is in the team meeting invitation."
  Then include this as the FINAL article entry in the create_video call:
    image_url:  null
    audio_path: (path returned for this closing audio)
    label:      "Office Hours | Confluence Page"
    message:    "You can find more info and links to these assets from the Office Hours Confluence page. See the team meeting invite for the link."

Track image_url, audio_path, author, and url for each URL.
After ALL URLs are processed AND the closing audio is generated, call create_video ONCE
with the full articles list (including the closing slide as the last entry).
Each article entry must include: image_url, audio_path, label, author, url.
  label  — use the article index only, e.g. "[1/3]"
  author — the author name returned by the fetch tool (null if unknown)
  url    — the original source URL for this article (null for the closing slide)

If any fetch tool returns an error, skip that URL and continue with the rest.
"""


def run(entries: list[dict]) -> str:
    """
    Run the agent against the given entries.
    Each entry is {"url": str, "author": str | None}.
    Returns the final text response from the agent.
    """
    total    = len(entries)
    url_list = "\n".join(
        f"{i}. {e['url']}" + (f"  [author: {e['author']}]" if e.get("author") else "")
        for i, e in enumerate(entries, 1)
    )

    # ── Build the first user message ─────────────────────────────────────────
    first_message_content = (
        f"Process these {total} URLs and create a combined video.\n\n"
        f"{url_list}"
    )

    section("AGENT START")
    log("agent", f"Total URLs to process: {total}")
    log("agent", "URL list sent to Claude:", url_list)

    messages = [{
        "role": "user",
        "content": first_message_content,
    }]

    pause("agent")   # ← pause after showing first message

    print("[agent] Starting agentic loop ...\n")

    loop_count = 0

    while True:
        loop_count += 1
        section(f"LOOP ITERATION #{loop_count}")

        # ── Show exactly what is being sent to Claude ─────────────────────────
        _print_outgoing(SYSTEM_PROMPT, messages)
        pause("agent")

        # ── API call ──────────────────────────────────────────────────────────
        log("agent", f"Calling messages.create() → model={MODEL}, max_tokens=8192 ...")
        log("agent", f"Tools Passed to API: {ALL_TOOLS}")
        log("agent", f"messages to API: {messages}")
        response = _client.messages.create(
            model=MODEL,
            max_tokens=8192,
            system=SYSTEM_PROMPT,
            tools=ALL_TOOLS,
            messages=messages,
        )

        # ── Show exactly what Claude responded with ───────────────────────────
        log("agent", f"Raw Claude Response is : {response}")
        _print_incoming(response)

        # Print any plain text the agent emits (visible even without DEBUG)
        for block in response.content:
            if block.type == "text" and block.text.strip():
                print(f"[agent] {block.text.strip()}")

        pause("agent")

        # Done — no more tool calls
        if response.stop_reason == "end_turn":
            section("AGENT DONE")
            log("agent", "stop_reason=end_turn — exiting loop.")
            for block in response.content:
                if block.type == "text":
                    return block.text
            return "Done."

        if response.stop_reason != "tool_use":
            return f"Unexpected stop reason: {response.stop_reason}"

        # ── Add assistant turn to history ─────────────────────────────────────
        messages.append({"role": "assistant", "content": response.content})
        log("agent", "Appended assistant message to history (messages now has "
                     f"{len(messages)} entries).")

        # ── Execute each tool call and collect results ────────────────────────
        tool_results = []
        tool_use_blocks = [b for b in response.content if b.type == "tool_use"]
        log("agent", f"Number of tool_use blocks in this response: {len(tool_use_blocks)}")

        for block in response.content:
            if block.type != "tool_use":
                continue

            name  = block.name
            inp   = block.input
            print(f"  → tool: {name}({', '.join(f'{k}={str(v)[:40]}' for k, v in inp.items())})")

            section(f"TOOL CALL: {name}")
            log("agent", f"Tool name   : {name}")
            log("agent", f"Tool call ID: {block.id}")
            log("agent", "Tool input arguments:", inp)

            pause("agent")

            if name not in TOOL_MAP:
                result = {"error": f"Unknown tool: {name}"}
                log("agent", f"⚠ Unknown tool '{name}' — returning error.")
            else:
                try:
                    log("agent", f"Calling Python function: TOOL_MAP['{name}'](**inp)")
                    result = TOOL_MAP[name](**inp)
                except Exception as e:
                    result = {"error": str(e)}
                    log("agent", f"⚠ Tool raised exception: {e}")

            log("agent", f"Tool result from '{name}':", result)
            pause("agent")

            tool_results.append({
                "type":        "tool_result",
                "tool_use_id": block.id,
                "content":     json.dumps(result),
            })

        log("agent", f"All tool results collected ({len(tool_results)} total):", tool_results)
        messages.append({"role": "user", "content": tool_results})
        log("agent", f"Appended tool_result user message. messages now has {len(messages)} entries.")
        pause("agent")
