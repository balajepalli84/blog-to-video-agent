"""
Tool: generate_audio
Converts summary text to speech using edge-tts.
Returns the path to a temp MP3 file (caller must delete after use).
"""

import asyncio
import os
import tempfile
import edge_tts

from debug import log, section   # ← debug helpers

VOICE = "en-US-AriaNeural"

TOOL_DEFINITION = {
    "name": "generate_audio",
    "description": (
        "Convert a summary text to speech using a natural neural voice. "
        "Returns the file path of the generated MP3."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": "The summary text to convert to speech.",
            }
        },
        "required": ["text"],
    },
}


async def _synthesize(text: str, output_path: str):
    """
    Internal async coroutine.
    edge_tts.Communicate streams the audio from Microsoft's neural TTS service
    and saves it to output_path as an MP3 file.
    """
    log("audio", f"  _synthesize() — voice: {VOICE}")
    log("audio", f"  Text to speak ({len(text)} chars):", text)
    log("audio", f"  Output path: {output_path}")
    communicate = edge_tts.Communicate(text, VOICE)
    await communicate.save(output_path)
    log("audio", "  communicate.save() completed.")


def generate_audio(text: str) -> dict:
    """Generate TTS audio. Returns {"audio_path": "/path/to/file.mp3"}."""
    section(f"generate_audio ({len(text)} chars)")
    log("audio", f"Voice being used : {VOICE}")
    log("audio", f"Text to synthesise ({len(text)} chars):", text)

    # ── Create a temp file to hold the MP3 ───────────────────────────────────
    log("audio", "Creating temp file for MP3 output ...")
    tmp = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False)
    tmp_path = tmp.name
    tmp.close()
    log("audio", f"Temp file created at: {tmp_path}")

    # ── Run the async synthesis ───────────────────────────────────────────────
    log("audio", "Calling asyncio.run(_synthesize()) — this streams audio from Microsoft TTS ...")

    try:
        asyncio.run(_synthesize(text, tmp_path))

        # ── Check resulting file ──────────────────────────────────────────────
        if os.path.exists(tmp_path):
            file_size = os.path.getsize(tmp_path)
            log("audio", f"MP3 file created successfully:")
            log("audio", f"  Path      : {tmp_path}")
            log("audio", f"  File size : {file_size:,} bytes  ({file_size / 1024:.1f} KB)")
        else:
            log("audio", "WARNING: temp file does not exist after synthesis — possible error.")

        print(f"  [audio] OK — {tmp_path}")
        result = {"audio_path": tmp_path}
        log("audio", "Returning result:", result)
        return result

    except Exception as e:
        log("audio", f"edge-tts synthesis failed: {e}")
        print(f"  [audio] Error: {e}")
        return {"error": str(e)}
