import os
import json
import re
from pathlib import Path
from typing import Dict, Any, Optional
import yt_dlp
from app.core.config import config

class YouTubeDownloader:
    def __init__(self, temp_dir: Optional[Path] = None):
        self.temp_dir = temp_dir or config.TEMP_DIR

    @staticmethod
    def extract_video_id(url: str) -> Optional[str]:
        patterns = [
            r'(?:v=|\/)([0-9A-Za-z_-]{11}).*',
            r'youtu\.be\/([0-9A-Za-z_-]{11})',
            r'youtube\.com\/shorts\/([0-9A-Za-z_-]{11})'
        ]
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        return None

    def validate_and_get_info(self, url: str) -> Dict[str, Any]:
        """
        Validates if video exists, is public and downloadable.
        Returns video metadata dictionary.
        """
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'skip_download': True,
        }

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                
                if not info:
                    return {"valid": False, "error": "Could not retrieve video information."}

                duration = info.get('duration', 0)
                title = info.get('title', 'Unknown Title')
                uploader = info.get('uploader', 'Unknown Uploader')
                thumbnail = info.get('thumbnail', '')
                video_id = info.get('id', self.extract_video_id(url) or 'unknown')

                # Processing time estimate:
                # ~1.5x video duration for transcription + LLM scoring + FFmpeg rendering
                est_minutes = round((duration * 0.25) / 60, 1)
                est_text = f"~{max(1, int(est_minutes))} min" if est_minutes >= 1 else "< 1 min"

                return {
                    "valid": True,
                    "video_id": video_id,
                    "title": title,
                    "uploader": uploader,
                    "duration": duration,
                    "duration_formatted": f"{int(duration // 60)}:{int(duration % 60):02d}",
                    "thumbnail": thumbnail,
                    "estimated_processing_time": est_text,
                    "webpage_url": info.get('webpage_url', url)
                }

        except yt_dlp.utils.DownloadError as e:
            err_msg = str(e)
            if "Private video" in err_msg:
                return {"valid": False, "error": "This video is private."}
            elif "Sign in to confirm your age" in err_msg:
                return {"valid": False, "error": "This video is age-restricted."}
            elif "Video unavailable" in err_msg:
                return {"valid": False, "error": "Video unavailable or deleted."}
            else:
                return {"valid": False, "error": f"YouTube download error: {err_msg[:120]}"}
        except Exception as e:
            return {"valid": False, "error": f"Unexpected validation error: {str(e)}"}

    def download_audio_and_video(self, url: str, video_id: str) -> Dict[str, str]:
        """
        Downloads high quality audio stream for transcription and 1080p/720p video for editing.
        Returns dict with paths to audio and video files.
        """
        video_dir = self.temp_dir / video_id
        video_dir.mkdir(parents=True, exist_ok=True)

        audio_path = video_dir / "source_audio.wav"
        video_path = video_dir / "source_video.mp4"

        # Check if already downloaded in cache
        if audio_path.exists() and video_path.exists():
            return {
                "audio_path": str(audio_path),
                "video_path": str(video_path),
                "video_dir": str(video_dir)
            }

        common_opts = {
            'quiet': True,
            'no_warnings': True,
            'retries': 10,
            'fragment_retries': 10,
            'socket_timeout': 30,
            'continuedl': True,
            'nocheckcertificate': True,
            'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        }

        try:
            # 1. Download Audio (WAV 16kHz for Whisper)
            audio_opts = {
                **common_opts,
                'format': 'bestaudio/best',
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'wav',
                    'preferredquality': '192',
                }],
                'outtmpl': str(video_dir / "source_audio"),
            }

            with yt_dlp.YoutubeDL(audio_opts) as ydl:
                ydl.download([url])

            # 2. Download Video (Best MP4 <= 1080p)
            video_opts = {
                **common_opts,
                'format': 'bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[ext=mp4]/best',
                'outtmpl': str(video_path),
                'merge_output_format': 'mp4'
            }

            with yt_dlp.YoutubeDL(video_opts) as ydl:
                ydl.download([url])

        except Exception as e:
            # If download fails partway, clean up broken incomplete files
            for p in [audio_path, video_path]:
                if p.exists():
                    try: p.unlink()
                    except: pass
            raise RuntimeError(f"YouTube download interrupted/failed: {str(e)}")

        return {
            "audio_path": str(audio_path),
            "video_path": str(video_path),
            "video_dir": str(video_dir)
        }

downloader = YouTubeDownloader()
