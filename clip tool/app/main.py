import os
import json
import time
import asyncio
from pathlib import Path
from typing import List, Dict, Any, Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.core.config import config
from app.core.quota_tracker import quota_tracker
from app.core.downloader import downloader
from app.core.history_manager import history_manager
from app.pipeline.transcriber import transcriber
from app.pipeline.clip_finder import clip_finder
from app.pipeline.video_editor import video_editor
from app.pipeline.subtitle_generator import subtitle_generator
from app.pipeline.caption_generator import caption_generator
from app.pipeline.duplicate_detector import duplicate_detector

app = FastAPI(title="Auto-Clip Studio AI", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Active WebSockets connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: Dict[str, Any]):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                pass

manager = ConnectionManager()

# Data models
class ValidateRequest(BaseModel):
    url: str

class AnalyzeRequest(BaseModel):
    url: str
    api_key: Optional[str] = ""

class RenderClipRequest(BaseModel):
    video_id: str
    clip_id: str
    title: str
    start_time: float
    end_time: float
    hook: str
    reasoning: str
    score: int
    remove_silence: bool = True
    enable_subtitles: bool = True
    enable_punch_in: bool = True
    api_key: Optional[str] = ""

class BatchProcessRequest(BaseModel):
    urls: List[str]
    api_key: Optional[str] = ""

# Serve static dashboard files and generated export media
app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.mount("/exports", StaticFiles(directory=str(config.EXPORTS_DIR)), name="exports")
app.mount("/temp", StaticFiles(directory=str(config.TEMP_DIR)), name="temp")

@app.get("/")
def serve_index():
    return FileResponse("app/static/index.html")

@app.websocket("/ws/progress")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)

@app.get("/api/quota")
def get_quota_stats():
    return quota_tracker.get_stats()

@app.post("/api/validate")
def validate_url(req: ValidateRequest):
    if not req.url or not req.url.strip():
        raise HTTPException(status_code=400, detail="YouTube URL is required.")
    
    info = downloader.validate_and_get_info(req.url.strip())
    if not info.get("valid"):
        raise HTTPException(status_code=400, detail=info.get("error", "Invalid YouTube link."))
    
    return info

@app.post("/api/analyze")
async def analyze_video(req: AnalyzeRequest):
    url = req.url.strip()
    
    # 1. Validate Link
    info = downloader.validate_and_get_info(url)
    if not info.get("valid"):
        raise HTTPException(status_code=400, detail=info.get("error"))

    video_id = info["video_id"]
    await manager.broadcast({"status": "downloading", "message": f"Downloading source audio & video for: {info['title']}"})

    # 2. Download audio and video streams
    try:
        media_paths = await asyncio.to_thread(downloader.download_audio_and_video, url, video_id)
        audio_path = media_paths["audio_path"]
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Download failed due to network interruption: {str(e)}")
    
    await manager.broadcast({"status": "transcribing", "message": "Transcribing video & generating word timestamps..."})

    # 3. Transcribe audio
    transcript_data = await asyncio.to_thread(transcriber.transcribe, audio_path)
    
    await manager.broadcast({"status": "scoring", "message": "Scoring viral clip candidates with Gemini LLM..."})

    # 4. Discover & rank viral clips
    clips = await asyncio.to_thread(clip_finder.discover_clips, transcript_data, req.api_key or "")

    # 5. Check duplicate overlaps with previously exported clips
    existing_exports = get_all_exports_metadata()
    for clip in clips:
        dup = duplicate_detector.check_overlap(clip["start_time"], clip["end_time"], existing_exports)
        clip["is_duplicate"] = dup["is_duplicate"]
        clip["duplicate_info"] = dup

    # Save candidate clips session cache & persistent history
    cache_path = Path(media_paths["video_dir"]) / "candidates.json"
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump({"info": info, "clips": clips}, f, indent=2)

    history_manager.add_analyzed_session(info, clips)

    await manager.broadcast({"status": "completed", "message": f"Found {len(clips)} viral candidate clips!"})

    return {
        "info": info,
        "clips": clips,
        "transcript_summary": transcript_data.get("full_text", "")[:300] + "..."
    }

@app.get("/api/history")
def get_history():
    return history_manager.get_all_history()

@app.get("/api/history/{video_id}")
def get_history_session(video_id: str):
    session = history_manager.get_session(video_id)
    if not session:
        raise HTTPException(status_code=404, detail="History session not found.")
    return session

@app.delete("/api/history/{video_id}")
def delete_history_session(video_id: str):
    success = history_manager.delete_session(video_id)
    return {"success": success}

@app.post("/api/render")
async def render_approved_clip(req: RenderClipRequest):
    video_dir = config.TEMP_DIR / req.video_id
    video_path = video_dir / "source_video.mp4"
    transcript_file = video_dir / "transcript.json"

    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Source video session not found. Please analyze video first.")

    await manager.broadcast({"status": "rendering", "message": f"Editing 9:16 vertical clip: '{req.title}'..."})

    # 1. Load transcript for subtitle generation
    words = []
    if transcript_file.exists():
        with open(transcript_file, "r", encoding="utf-8") as f:
            t_data = json.load(f)
            for seg in t_data.get("segments", []):
                words.extend(seg.get("words", []))

    # 2. Generate ASS bouncing subtitles if enabled
    ass_sub_path = None
    if req.enable_subtitles and words:
        ass_sub_path = str(video_dir / f"{req.clip_id}.ass")
        subtitle_generator.generate_ass_subtitles(words, ass_sub_path, req.start_time)

    # 3. Create export destination
    export_clip_dir = config.EXPORTS_DIR / f"{req.video_id}_{req.clip_id}"
    export_clip_dir.mkdir(parents=True, exist_ok=True)
    
    out_mp4 = export_clip_dir / "clip.mp4"

    # 4. Render vertical video with OpenCV speaker tracking & FFmpeg
    render_res = await asyncio.to_thread(
        video_editor.render_clip,
        source_video_path=str(video_path),
        start_time=req.start_time,
        end_time=req.end_time,
        output_path=str(out_mp4),
        ass_subtitles_path=ass_sub_path,
        remove_silence=req.remove_silence,
        enable_punch_in=req.enable_punch_in
    )

    # 5. Generate human captions & platform metadata (YouTube Shorts, IG Reels, TikTok)
    await manager.broadcast({"status": "captions", "message": "Writing human-style caption & platform metadata..."})
    
    # Extract transcript excerpt for clip range
    clip_text = " ".join([w["word"] for w in words if req.start_time <= w.get("start", 0) <= req.end_time])
    
    meta_package = caption_generator.generate_human_captions_and_metadata(
        clip_title=req.title,
        clip_transcript=clip_text or req.title,
        hook=req.hook,
        reasoning=req.reasoning,
        api_key=req.api_key or ""
    )

    # Combine full export package metadata
    export_package = {
        "clip_id": req.clip_id,
        "video_id": req.video_id,
        "title": req.title,
        "start_time": req.start_time,
        "end_time": req.end_time,
        "duration": render_res["duration"],
        "score": req.score,
        "hook": req.hook,
        "reasoning": req.reasoning,
        "video_url": f"/exports/{req.video_id}_{req.clip_id}/clip.mp4",
        "thumbnail_url": f"/exports/{req.video_id}_{req.clip_id}/clip_thumb.jpg" if Path(render_res["thumbnail"]).exists() else "",
        "human_caption": meta_package.get("human_caption", ""),
        "youtube_shorts": meta_package.get("youtube_shorts", {}),
        "instagram_reels": meta_package.get("instagram_reels", {}),
        "tiktok": meta_package.get("tiktok", {}),
        "rendered_at": time.strftime("%Y-%m-%d %H:%M:%S")
    }

    # Save meta JSON file
    with open(export_clip_dir / "metadata.json", "w", encoding="utf-8") as f:
        json.dump(export_package, f, indent=2)

    await manager.broadcast({"status": "completed", "message": f"Successfully exported '{req.title}'!"})

    return export_package

@app.get("/api/exports")
def list_exports():
    return get_all_exports_metadata()

def get_all_exports_metadata() -> List[Dict[str, Any]]:
    exports = []
    if not config.EXPORTS_DIR.exists():
        return exports

    for item in config.EXPORTS_DIR.iterdir():
        meta_file = item / "metadata.json"
        if meta_file.exists():
            try:
                with open(meta_file, "r", encoding="utf-8") as f:
                    exports.append(json.load(f))
            except Exception:
                pass
    return sorted(exports, key=lambda x: x.get("rendered_at", ""), reverse=True)
