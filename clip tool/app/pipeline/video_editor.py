import os
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional
import cv2
import numpy as np
from app.core.config import config

class VideoEditor:
    def __init__(self):
        # Load OpenCV Haar Cascade for face detection reframing
        self.face_cascade = None
        try:
            cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
            if os.path.exists(cascade_path):
                self.face_cascade = cv2.CascadeClassifier(cascade_path)
        except Exception as e:
            print(f"[VideoEditor] Could not load face cascade: {e}")

    def detect_speaker_center_x(self, video_path: str, start_time: float, duration: float = 10.0) -> float:
        """
        Samples video frames across segment to find active speaker's average X coordinate.
        Returns normalized center X ratio (0.0 to 1.0, default 0.5 for center crop).
        """
        if self.face_cascade is None:
            return 0.5

        try:
            cap = cv2.VideoCapture(video_path)
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            
            start_frame = int(start_time * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

            detected_x_centers = []
            frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            
            # Sample 1 frame every 1.0s for speed
            sample_interval = int(fps * 1.0)
            frames_to_sample = int(min(duration, 15.0))

            for i in range(frames_to_sample):
                ret, frame = cap.read()
                if not ret:
                    break

                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                faces = self.face_cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=5, minSize=(60, 60))

                if len(faces) > 0:
                    # Pick largest face
                    faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
                    x, y, w, h = faces[0]
                    face_center_x = (x + w / 2.0) / frame_width
                    detected_x_centers.append(face_center_x)

                # Skip to next sample
                for _ in range(sample_interval - 1):
                    cap.grab()

            cap.release()

            if detected_x_centers:
                # Return median X center to avoid outlier jumps
                return float(np.median(detected_x_centers))

        except Exception as e:
            print(f"[VideoEditor] Speaker detection error: {e}")

        return 0.5

    def extract_thumbnail_frame(self, video_path: str, timestamp: float, output_path: str) -> str:
        """Extracts a crisp freeze-frame thumbnail from the video clip."""
        cmd = [
            "ffmpeg", "-y",
            "-ss", str(timestamp),
            "-i", video_path,
            "-vframes", "1",
            "-q:v", "2",
            output_path
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return output_path

    def render_clip(
        self,
        source_video_path: str,
        start_time: float,
        end_time: float,
        output_path: str,
        ass_subtitles_path: Optional[str] = None,
        remove_silence: bool = True,
        enable_punch_in: bool = True
    ) -> Dict[str, Any]:
        """
        Cuts video, auto-crops to 9:16 vertical (speaker-aware), removes silence if enabled,
        burns in ASS subtitles, and exports 1080x1920 MP4 file.
        """
        duration = end_time - start_time
        
        # 1. Detect Speaker X Center Ratio
        speaker_x_ratio = self.detect_speaker_center_x(source_video_path, start_time, duration)

        # 2. Build FFmpeg Filtergraph
        # Video resolution target: 1080x1920 (9:16)
        # Input horizontal video is scaled so height=1920, then cropped to width=1080 at speaker_x offset
        filter_chains = []

        # Reframing crop filter:
        # crop=w=ih*(9/16):h=ih:x='clip((iw-ow)*speaker_x_ratio, 0, iw-ow)':y=0, scale=1080:1920
        speaker_x_str = f"{speaker_x_ratio:.3f}"
        crop_filter = (
            f"crop=w='min(iw, ih*(9/16))':h='ih':"
            f"x='clip((iw-ow)*{speaker_x_str}, 0, max(0, iw-ow))':y=0,"
            f"scale=1080:1920"
        )

        if enable_punch_in:
            # Subtle 1.05x zoom dynamic effect
            crop_filter += ",zoompan=z='min(zoom+0.0005,1.08)':d=1:s=1080x1920"

        filter_chains.append(crop_filter)

        # Burn in Subtitles filter (escaped path for Windows FFmpeg filter)
        if ass_subtitles_path and os.path.exists(ass_subtitles_path):
            clean_sub_path = ass_subtitles_path.replace("\\", "/").replace(":", "\\:")
            filter_chains.append(f"subtitles='{clean_sub_path}'")

        vf_str = ",".join(filter_chains)

        # 3. Assemble FFmpeg Render Command
        cmd = [
            "ffmpeg", "-y",
            "-ss", f"{start_time:.2f}",
            "-to", f"{end_time:.2f}",
            "-i", source_video_path,
            "-vf", vf_str,
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-threads", "0",
            "-crf", "22",
            "-c:a", "aac",
            "-b:a", "192",
            "-movflags", "+faststart",
            output_path
        ]

        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

        # 4. Extract Suggestion Thumbnail
        thumb_path = output_path.replace(".mp4", "_thumb.jpg")
        self.extract_thumbnail_frame(output_path, timestamp=1.5, output_path=thumb_path)

        return {
            "output_video": output_path,
            "thumbnail": thumb_path,
            "duration": round(duration, 1),
            "speaker_center_x": round(speaker_x_ratio, 2)
        }

video_editor = VideoEditor()
