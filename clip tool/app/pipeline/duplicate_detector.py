import os
import json
from pathlib import Path
from typing import List, Dict, Any

class DuplicateDetector:
    def check_overlap(self, new_clip_start: float, new_clip_end: float, existing_clips: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Checks if candidate clip overlaps > 70% with any previously exported clip from the same video.
        """
        new_duration = new_clip_end - new_clip_start
        if new_duration <= 0:
            return {"is_duplicate": False, "overlap_percent": 0}

        for ext in existing_clips:
            ext_start = float(ext.get("start_time", 0))
            ext_end = float(ext.get("end_time", 0))

            # Calculate intersection
            overlap_start = max(new_clip_start, ext_start)
            overlap_end = min(new_clip_end, ext_end)

            if overlap_end > overlap_start:
                overlap_len = overlap_end - overlap_start
                overlap_ratio = overlap_len / new_duration

                if overlap_ratio >= 0.65:
                    return {
                        "is_duplicate": True,
                        "overlap_percent": round(overlap_ratio * 100, 1),
                        "conflicting_clip": ext.get("title", "Existing Export")
                    }

        return {"is_duplicate": False, "overlap_percent": 0}

duplicate_detector = DuplicateDetector()
