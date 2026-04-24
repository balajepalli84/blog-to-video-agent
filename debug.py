"""
debug.py
--------
Global debug flags and helper functions.

HOW TO USE
----------
1. Open this file and set the flags below.
2. Run your script normally — extra output appears automatically.

FLAGS
-----
  DEBUG = False   →  print detailed logs at every step
  STEP  = False   →  pause at each step so you can read the output
                    (STEP only works when DEBUG is also True)

USAGE IN ANY MODULE
-------------------
    from debug import log, pause

    log("my-tool", "About to call the API", data={"key": "value"})
    pause("my-tool")   # waits for Enter if STEP=True
"""

import inspect
import json
import os

# ── Set these two flags to control debug behaviour ───────────────────────────
DEBUG = False    # ← change to True to see verbose output
STEP  = False    # ← change to True to pause between steps (DEBUG must be True)
# ─────────────────────────────────────────────────────────────────────────────


# ANSI colour codes (work in Windows Terminal / modern cmd)
_CYAN   = "\033[96m"
_YELLOW = "\033[93m"
_GREEN  = "\033[92m"
_RESET  = "\033[0m"
_DIM    = "\033[2m"
_BOLD   = "\033[1m"


def _caller_location(depth: int = 2) -> str:
    """
    Walk up the call stack `depth` frames and return  'filename.py : line N'
    so every log/pause shows exactly where in the code it was called from.
    """
    try:
        frame = inspect.stack()[depth]
        filename = os.path.basename(frame.filename)   # just the filename, not full path
        lineno   = frame.lineno
        funcname = frame.function
        return f"{filename}:{lineno}  in {funcname}()"
    except Exception:
        return "unknown location"


def log(label: str, msg: str, data=None):
    """
    Print a debug message when DEBUG=True.
    Automatically shows which file + line called this.

    Parameters
    ----------
    label : str   Short tag shown in brackets, e.g. "agent", "fetch", "audio"
    msg   : str   Human-readable description of what's happening
    data  :       Optional value to display (str, dict, list, or anything)
    """
    if not DEBUG:
        return

    location = _caller_location(depth=2)
    print(f"\n{_CYAN}  🔍 [{label}]{_RESET} {_BOLD}{msg}{_RESET}")
    print(f"{_DIM}     📍 {location}{_RESET}")

    if data is not None:
        _print_data(data)


def pause(label: str):
    """
    If both DEBUG=True and STEP=True, show the caller location and wait for Enter.
    Call this after each major step so you can read the output before
    execution moves to the next step.
    """
    if not (DEBUG and STEP):
        return
    location = _caller_location(depth=2)
    print(f"\n{_YELLOW}  ⏸  [{label}]  📍 {location}  ── Press Enter to continue ──{_RESET}", end="", flush=True)
    input()


def section(title: str):
    """Print a bold section header (DEBUG=True only). Useful at the start of a function."""
    if not DEBUG:
        return
    bar = "─" * 60
    print(f"\n{_GREEN}{_BOLD}  ┌{bar}┐")
    print(f"  │  {title:<58}│")
    print(f"  └{bar}┘{_RESET}")


# ── Internal helper ───────────────────────────────────────────────────────────

def _print_data(data, indent: str = "       "):
    """Pretty-print data beneath a log() call, truncating if very long."""
    MAX_CHARS = 800

    if isinstance(data, str):
        preview = data if len(data) <= MAX_CHARS else data[:MAX_CHARS] + "…(truncated)"
        for line in preview.splitlines():
            print(f"{_DIM}{indent}{line}{_RESET}")

    elif isinstance(data, (dict, list)):
        try:
            pretty = json.dumps(data, indent=2, default=str)
        except Exception:
            pretty = str(data)
        if len(pretty) > MAX_CHARS:
            pretty = pretty[:MAX_CHARS] + "\n" + indent + "…(truncated)"
        for line in pretty.splitlines():
            print(f"{_DIM}{indent}{line}{_RESET}")

    else:
        text = str(data)
        if len(text) > MAX_CHARS:
            text = text[:MAX_CHARS] + "…(truncated)"
        print(f"{_DIM}{indent}{text}{_RESET}")
