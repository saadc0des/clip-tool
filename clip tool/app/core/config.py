import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
EXPORTS_DIR = BASE_DIR / "exports"
TEMP_DIR = BASE_DIR / "temp"

EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
TEMP_DIR.mkdir(parents=True, exist_ok=True)

class Config:
    # Directory paths
    BASE_DIR: Path = BASE_DIR
    EXPORTS_DIR: Path = EXPORTS_DIR
    TEMP_DIR: Path = TEMP_DIR

    # API Keys (Loaded from environment if available)
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")

    # Default Whisper model size (tiny, base, small, medium, large-v3)
    # 'base' or 'small' provides high accuracy with fast CPU processing speed.
    DEFAULT_WHISPER_MODEL: str = os.getenv("WHISPER_MODEL", "base")

    # Processing Defaults
    DEFAULT_MIN_CLIP_SCORE: int = 70
    DEFAULT_MIN_CLIP_DURATION: int = 15  # seconds
    DEFAULT_MAX_CLIP_DURATION: int = 60  # seconds

    # Subtitle styling presets
    SUBTITLE_FONT: str = "Arial"
    SUBTITLE_FONT_SIZE: int = 24
    SUBTITLE_PRIMARY_COLOR: str = "&H00FFFFFF"  # White
    SUBTITLE_HIGHLIGHT_COLOR: str = "&H0000FFFF"  # Yellow (&H00BBFF00 in ASS format)
    SUBTITLE_OUTLINE_COLOR: str = "&H00000000"   # Black

config = Config()
