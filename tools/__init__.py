from .fetch_tool         import TOOL_DEFINITION as FETCH_TOOL,         fetch_article
from .youtube_fetch_tool import TOOL_DEFINITION as YOUTUBE_FETCH_TOOL, youtube_fetch_article
from .summarize_tool     import TOOL_DEFINITION as SUMMARIZE_TOOL,     summarize_article
from .audio_tool         import TOOL_DEFINITION as AUDIO_TOOL,         generate_audio
from .video_tool         import TOOL_DEFINITION as VIDEO_TOOL,         create_video

# All tool definitions passed to the Claude API
ALL_TOOLS = [FETCH_TOOL, YOUTUBE_FETCH_TOOL, SUMMARIZE_TOOL, AUDIO_TOOL, VIDEO_TOOL]

# Dispatch map: tool name → Python function
TOOL_MAP = {
    "fetch_article":         fetch_article,
    "youtube_fetch_article": youtube_fetch_article,
    "summarize_article":     summarize_article,
    "generate_audio":        generate_audio,
    "create_video":          create_video,
}
