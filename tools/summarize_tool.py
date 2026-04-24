"""
Tool: summarize_article
Summarizes a blog post in 2 sentences using Claude Haiku.
Opens with the author's name when available.
"""

import os
from anthropic import Anthropic
from dotenv import load_dotenv

from debug import log, section   # ← debug helpers

load_dotenv()

_client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
MODEL   = "claude-haiku-4-5-20251001"

TOOL_DEFINITION = {
    "name": "summarize_article",
    "description": (
        "Summarize a blog article in 2 concise sentences under 60 words. "
        "Opens with 'In this blog post, <author> talks about...' if author is known."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": "The article body text to summarize.",
            },
            "author": {
                "type": "string",
                "description": "Author name extracted from the article. Null if unknown.",
            },
        },
        "required": ["text"],
    },
}

_PROMPT = """\
You are a professional team member presenting updates to colleagues in a clear, polished tone.

{author_instruction}

Write exactly 2 sentences in natural spoken language — professional yet approachable, suitable
for a team meeting. Avoid contractions that sound too casual. Under 60 words total. No bullet
points. Do NOT use gendered pronouns (he/she/his/her/him/his) — refer to the author by name or
use neutral phrasing such as "the author", "this post", or "the piece".
Highlight the single most interesting or useful takeaway from the article.

Article:
{text}"""


def summarize_article(text: str, author: str = None) -> dict:
    """Call Claude Haiku to produce a 2-sentence spoken summary."""
    section(f"summarize_article (author={author or 'unknown'})")
    log("summarize", f"Input text length: {len(text)} chars")
    log("summarize", f"Author argument  : {author or '(none provided)'}")
    log("summarize", "Input text preview (first 300 chars):", text[:300])

    # ── Build the author instruction for the prompt ───────────────────────────
    if author:
        author_instruction = (
            f'The author is "{author}". '
            f'Open with the author\'s name, e.g.: "{author} has published a post on..." '
            f'or "In this article, {author} explores..."'
        )
        log("summarize", "Author IS known — prompt will instruct Claude to open with author's name.")
    else:
        author_instruction = (
            'Author is unknown. '
            'Open professionally, e.g.: "A new article has been published covering..." '
            'or "The team has shared a useful post on..."'
        )
        log("summarize", "Author is UNKNOWN — prompt will use generic professional opening.")

    # ── Build the full prompt ─────────────────────────────────────────────────
    full_prompt = _PROMPT.format(
        author_instruction=author_instruction,
        text=text[:8000],
    )
    log("summarize", f"Full prompt being sent to Claude ({MODEL}):", full_prompt)
    log("summarize", f"max_tokens=150  (plenty for 2 sentences)")

    # ── Call Claude Haiku ─────────────────────────────────────────────────────
    log("summarize", "Calling _client.messages.create() ...")
    try:
        msg = _client.messages.create(
            model=MODEL,
            max_tokens=150,
            messages=[{
                "role": "user",
                "content": full_prompt,
            }],
        )

        log("summarize", "Claude response received:")
        log("summarize", f"  stop_reason  : {msg.stop_reason}")
        log("summarize", f"  input_tokens : {msg.usage.input_tokens}")
        log("summarize", f"  output_tokens: {msg.usage.output_tokens}")
        log("summarize", f"  content blocks: {len(msg.content)}")

        summary = msg.content[0].text.strip()

        log("summarize", f"Raw summary from Claude ({len(summary)} chars):", summary)

        print(f"  [summarize] OK — {summary[:80]}...")
        return {"summary": summary}

    except Exception as e:
        log("summarize", f"Claude API call failed: {e}")
        print(f"  [summarize] Error: {e}")
        return {"error": str(e)}
