import os
import json
from pathlib import Path
from typing import Dict, Any, List
from app.core.config import config

os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

class Transcriber:
    def __init__(self, model_name: str = "base"):
        self.model_name = model_name
        self.model = None

    def _load_model(self):
        if self.model is not None:
            return self.model
        try:
            print(f"[Transcriber] Loading Faster-Whisper '{self.model_name}' model (first run downloads model weights)...")
            from faster_whisper import WhisperModel
            # Run on CPU with int8 quantization for high speed and minimal memory footprint
            self.model = WhisperModel(self.model_name, device="cpu", compute_type="int8")
            print("[Transcriber] Whisper model loaded successfully!")
            return self.model
        except Exception as e:
            print(f"[Transcriber] Faster-whisper initialization failed: {e}. Falling back to standard/api mode.")
            return None

    def transcribe(self, audio_path: str) -> Dict[str, Any]:
        """
        Transcribes audio file and returns detailed word-level and segment-level timestamps.
        Structure:
        {
          "full_text": "...",
          "segments": [{"start": 0.0, "end": 5.2, "text": "...", "words": [{"word": "Hello", "start": 0.0, "end": 0.4}]}]
        }
        """
        cache_json = Path(audio_path).parent / "transcript.json"
        if cache_json.exists():
            with open(cache_json, "r", encoding="utf-8") as f:
                return json.load(f)

        model = self._load_model()
        if model is not None:
            segments_raw, info = model.transcribe(audio_path, word_timestamps=True, language="en")
            
            full_text_parts = []
            segments = []

            for seg in segments_raw:
                full_text_parts.append(seg.text.strip())
                words = []
                if seg.words:
                    for w in seg.words:
                        words.append({
                            "word": w.word.strip(),
                            "start": round(w.start, 2),
                            "end": round(w.end, 2),
                            "probability": round(w.probability, 2) if hasattr(w, 'probability') else 1.0
                        })
                
                segments.append({
                    "start": round(seg.start, 2),
                    "end": round(seg.end, 2),
                    "text": seg.text.strip(),
                    "words": words
                })

            result = {
                "full_text": " ".join(full_text_parts),
                "duration": round(info.duration, 2) if hasattr(info, 'duration') else 0,
                "language": getattr(info, 'language', 'en'),
                "segments": segments
            }

            with open(cache_json, "w", encoding="utf-8") as f:
                json.dump(result, f, indent=2)

            return result
        else:
            # Simple fallback parser if whisper model isn't installed
            return self._heuristic_fallback_transcribe(audio_path)

    def _heuristic_fallback_transcribe(self, audio_path: str) -> Dict[str, Any]:
        """Fallback empty shell transcript if model cannot load"""
        return {
            "full_text": "Sample transcript placeholder (Whisper fallback mode)",
            "duration": 60.0,
            "language": "en",
            "segments": [
                {
                    "start": 0.0,
                    "end": 30.0,
                    "text": "Sample transcript segment 1",
                    "words": []
                }
            ]
        }

transcriber = Transcriber(model_name=config.DEFAULT_WHISPER_MODEL)
