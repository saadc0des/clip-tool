import json
import time
from pathlib import Path
from typing import List, Dict, Any, Optional
from app.core.config import config

class HistoryManager:
    def __init__(self):
        self.history_file = config.BASE_DIR / "exports" / "history.json"
        self._ensure_history_file()

    def _ensure_history_file(self):
        if not self.history_file.exists():
            self.history_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.history_file, "w", encoding="utf-8") as f:
                json.dump([], f, indent=2)

    def _load_history(self) -> List[Dict[str, Any]]:
        self._ensure_history_file()
        try:
            with open(self.history_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    def _save_history(self, records: List[Dict[str, Any]]):
        self.history_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.history_file, "w", encoding="utf-8") as f:
            json.dump(records, f, indent=2)

    def add_analyzed_session(self, video_info: Dict[str, Any], clips: List[Dict[str, Any]]) -> Dict[str, Any]:
        records = self._load_history()
        video_id = video_info.get("video_id", "")

        # Check if already exists, update if so
        existing_idx = next((i for i, r in enumerate(records) if r.get("video_id") == video_id), None)
        
        session_data = {
            "video_id": video_id,
            "title": video_info.get("title", "Unknown Title"),
            "uploader": video_info.get("uploader", "Unknown Channel"),
            "duration_formatted": video_info.get("duration_formatted", "0:00"),
            "duration": video_info.get("duration", 0),
            "thumbnail": video_info.get("thumbnail", ""),
            "url": video_info.get("webpage_url", ""),
            "analyzed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "clips": clips,
            "clips_count": len(clips)
        }

        if existing_idx is not None:
            records[existing_idx] = session_data
        else:
            records.insert(0, session_data)

        # Keep top 50 recent sessions
        self._save_history(records[:50])
        return session_data

    def get_all_history(self) -> List[Dict[str, Any]]:
        return self._load_history()

    def get_session(self, video_id: str) -> Optional[Dict[str, Any]]:
        records = self._load_history()
        return next((r for r in records if r.get("video_id") == video_id), None)

    def delete_session(self, video_id: str) -> bool:
        records = self._load_history()
        new_records = [r for r in records if r.get("video_id") != video_id]
        if len(new_records) != len(records):
            self._save_history(new_records)
            return True
        return False

history_manager = HistoryManager()
