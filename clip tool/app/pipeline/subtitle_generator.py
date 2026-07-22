import os
from pathlib import Path
from typing import Dict, Any, List

class SubtitleGenerator:
    def __init__(self, font_name: str = "Arial", font_size: int = 24):
        self.font_name = font_name
        self.font_size = font_size

    def _format_ass_time(self, seconds: float) -> str:
        """Converts float seconds to ASS timestamp format: H:MM:SS.cs"""
        hrs = int(seconds // 3600)
        mins = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        centisecs = int(round((seconds - int(seconds)) * 100))
        if centisecs >= 100:
            centisecs = 99
        return f"{hrs:01d}:{mins:02d}:{secs:02d}.{centisecs:02d}"

    def generate_ass_subtitles(self, words: List[Dict[str, Any]], output_path: str, clip_start: float) -> str:
        """
        Generates Advanced SubStation Alpha (.ass) subtitle file with active word highlighting.
        clip_start is subtracted so subtitle timestamps start at 00:00:00.00 for the cut clip.
        """
        # Filter words for this clip range
        clip_words = [
            w for w in words 
            if w.get("start", 0) >= (clip_start - 0.2)
        ]

        # Group words into short lines (3-5 words per screen line for vertical 9:16 reading ease)
        lines = []
        current_line_words = []

        for w in clip_words:
            # Adjust word start/end relative to clip start
            rel_w = {
                "word": w["word"],
                "start": max(0.0, w["start"] - clip_start),
                "end": max(0.05, w["end"] - clip_start)
            }
            current_line_words.append(rel_w)

            # End line after ~4 words or long gap
            if len(current_line_words) >= 4 or (len(current_line_words) > 0 and w.get("word", "").endswith((".", "?", "!"))):
                lines.append(current_line_words)
                current_line_words = []

        if current_line_words:
            lines.append(current_line_words)

        # Build ASS script
        ass_header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{self.font_name},72,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,6,3,2,60,60,400,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

        dialogue_lines = []
        for line in lines:
            if not line:
                continue

            line_start = line[0]["start"]
            line_end = line[-1]["end"]

            # For each word in the line, generate a highlight state
            for active_idx, target_word in enumerate(line):
                w_start = target_word["start"]
                # Display target word highlight for its active duration
                w_end = target_word["end"] if active_idx == len(line) - 1 else line[active_idx + 1]["start"]

                # Build styled line text: highlighted active word in Yellow/Cyan, others in White
                styled_words = []
                for idx, w in enumerate(line):
                    w_text = w["word"].upper()
                    if idx == active_idx:
                        # Highlighted active word: Bouncing size + Yellow color pop {\fscx115\fscy115\c&H0000FFFF&}
                        styled_words.append(f"{{\\fscx115\\fscy115\\c&H0000FFFF&}}{w_text}{{\\r}}")
                    else:
                        # Standard inactive word in white
                        styled_words.append(f"{{\\c&H00FFFFFF&}}{w_text}{{\\r}}")

                full_styled_text = " ".join(styled_words)
                start_str = self._format_ass_time(w_start)
                end_str = self._format_ass_time(w_end)

                dialogue_lines.append(f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{full_styled_text}")

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(ass_header + "\n".join(dialogue_lines))

        return output_path

subtitle_generator = SubtitleGenerator()
