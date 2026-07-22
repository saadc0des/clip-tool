import os
import json
import re
from typing import Dict, Any, List, Optional
import google.generativeai as genai
from app.core.config import config
from app.core.quota_tracker import quota_tracker

class ClipFinder:
    def __init__(self):
        self.min_score = config.DEFAULT_MIN_CLIP_SCORE
        self.min_duration = config.DEFAULT_MIN_CLIP_DURATION
        self.max_duration = config.DEFAULT_MAX_CLIP_DURATION

    def discover_clips(self, transcript_data: Dict[str, Any], api_key: str = "", provider: str = "gemini") -> List[Dict[str, Any]]:
        """
        Analyzes full video transcript and returns ranked candidate clips with viral scores and reasoning.
        """
        segments = transcript_data.get("segments", [])
        if not segments:
            return []

        # Prepare transcript formatted with timestamp markers
        formatted_transcript = ""
        for seg in segments:
            start_m = int(seg['start'] // 60)
            start_s = int(seg['start'] % 60)
            formatted_transcript += f"[{start_m:02d}:{start_s:02d}] (start: {seg['start']}s, end: {seg['end']}s) {seg['text']}\n"

        # Try Gemini API if key available or configured
        effective_gemini_key = api_key or config.GEMINI_API_KEY
        effective_groq_key = api_key or config.GROQ_API_KEY

        if provider.lower() == "gemini" and effective_gemini_key:
            clips = self._analyze_with_gemini(formatted_transcript, effective_gemini_key, transcript_data.get("duration", 0))
            if clips:
                return clips

        if effective_groq_key:
            clips = self._analyze_with_groq(formatted_transcript, effective_groq_key, transcript_data.get("duration", 0))
            if clips:
                return clips

        # Fallback to local rule-based NLP discovery if no API key or API call fails
        print("[ClipFinder] Using Rule-Based NLP Fallback Engine for clip discovery...")
        return self._analyze_with_local_nlp(segments, transcript_data.get("duration", 0))

    def _analyze_with_gemini(self, transcript_text: str, api_key: str, total_duration: float) -> List[Dict[str, Any]]:
        try:
            quota_tracker.wait_if_rate_limited("gemini")
            genai.configure(api_key=api_key)
            model = genai.GenerativeModel("gemini-1.5-flash")

            prompt = f"""
You are an expert short-form content producer for TikTok, YouTube Shorts, and Instagram Reels.
Analyze this video transcript and identify ONLY the clips with true viral potential (Score 70+ out of 100).
Do NOT target a fixed number of clips. A video might yield 1 clip or 8 clips, only return high-quality moments.

Evaluation criteria for each clip:
1. Strong Hook in first 1-2 seconds (curiosity, controversy, bold statement, punchline).
2. Self-Contained Narrative (makes complete sense without needing earlier video context).
3. Emotional Peak / Punchline / Controversy / Surprising Claim.
4. Fast Pacing & Natural Stopping Point (no trailing off or half-sentences).
5. Duration MUST be between 15 seconds and 60 seconds.

Return ONLY a valid JSON array of objects with this EXACT format:
[
  {{
    "title": "Short catchy clip working title",
    "start_time": 12.5,
    "end_time": 44.0,
    "score": 88,
    "hook": "The exact hook sentence opening the clip",
    "reasoning": "Detailed 2-sentence explanation of why this segment will perform well on Shorts/Reels/TikTok."
  }}
]

Transcript:
{transcript_text[:15000]}
"""
            response = model.generate_content(prompt)
            quota_tracker.record_call("gemini")
            
            raw_text = response.text.strip()
            # Clean JSON formatting wrappers
            if "```json" in raw_text:
                raw_text = raw_text.split("```json")[1].split("```")[0].strip()
            elif "```" in raw_text:
                raw_text = raw_text.split("```")[1].split("```")[0].strip()

            clips = json.loads(raw_text)
            return self._validate_and_rank_clips(clips, total_duration)

        except Exception as e:
            print(f"[ClipFinder] Gemini analysis failed: {e}")
            return []

    def _analyze_with_groq(self, transcript_text: str, api_key: str, total_duration: float) -> List[Dict[str, Any]]:
        try:
            from groq import Groq
            quota_tracker.wait_if_rate_limited("groq")
            client = Groq(api_key=api_key)

            prompt = f"""
You are a viral video editor. Analyze this transcript and return a JSON array of the highest-potential short-form clips (Score 70-100).
Duration must be 15-60s. Return ONLY valid JSON array with keys: title, start_time, end_time, score, hook, reasoning.

Transcript:
{transcript_text[:10000]}
"""
            completion = client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
            )
            quota_tracker.record_call("groq")
            raw_text = completion.choices[0].message.content.strip()

            if "```json" in raw_text:
                raw_text = raw_text.split("```json")[1].split("```")[0].strip()
            elif "```" in raw_text:
                raw_text = raw_text.split("```")[1].split("```")[0].strip()

            clips = json.loads(raw_text)
            return self._validate_and_rank_clips(clips, total_duration)
        except Exception as e:
            print(f"[ClipFinder] Groq analysis failed: {e}")
            return []

    def _analyze_with_local_nlp(self, segments: List[Dict[str, Any]], total_duration: float) -> List[Dict[str, Any]]:
        """Rule-based local NLP fallback scorer when APIs are unavailable"""
        clips = []
        n = len(segments)
        
        # High-value hook keywords
        hook_triggers = ["why", "how", "secret", "never", "always", "stop", "don't", "truth", "mistake", "money", "best", "worst", "crazy", "unbelievable", "imagine"]
        
        curr_start = None
        curr_end = None
        curr_text = []
        curr_words_count = 0

        for i, seg in enumerate(segments):
            if curr_start is None:
                curr_start = seg['start']
            
            curr_end = seg['end']
            curr_text.append(seg['text'])
            curr_words_count += len(seg['text'].split())
            
            dur = curr_end - curr_start

            if 20 <= dur <= 55:
                combined_text = " ".join(curr_text)
                first_words = combined_text.split()[:8]
                first_sentence = " ".join(first_words).lower()
                
                # Calculate heuristic score
                score = 65
                has_hook = any(trig in first_sentence for trig in hook_triggers)
                if has_hook:
                    score += 15
                if "?" in combined_text or "!" in combined_text:
                    score += 10
                if curr_words_count / max(1, dur) > 2.2: # Fast pacing
                    score += 10

                if score >= self.min_score:
                    clips.append({
                        "title": f"Viral Segment #{len(clips)+1}",
                        "start_time": round(curr_start, 2),
                        "end_time": round(curr_end, 2),
                        "score": min(98, score),
                        "hook": " ".join(first_words) + "...",
                        "reasoning": f"High speech density ({round(curr_words_count/dur, 1)} words/sec) with strong engagement triggers in opening hook."
                    })
                    # Advance to next window
                    curr_start = None
                    curr_text = []
                    curr_words_count = 0

        return self._validate_and_rank_clips(clips, total_duration)

    def _validate_and_rank_clips(self, clips: List[Dict[str, Any]], total_duration: float) -> List[Dict[str, Any]]:
        valid_clips = []
        for i, c in enumerate(clips):
            st = float(c.get("start_time", 0))
            et = float(c.get("end_time", 0))
            score = int(c.get("score", 70))
            
            # Bound checks
            if st < 0: st = 0.0
            if total_duration > 0 and et > total_duration: et = total_duration
            
            dur = et - st
            if 10 <= dur <= 75 and score >= self.min_score:
                valid_clips.append({
                    "id": f"clip_{i+1}",
                    "title": c.get("title", f"Clip #{i+1}"),
                    "start_time": round(st, 2),
                    "end_time": round(et, 2),
                    "duration": round(dur, 1),
                    "score": score,
                    "hook": c.get("hook", ""),
                    "reasoning": c.get("reasoning", "High hook potential and self-contained story arc.")
                })

        # Sort descending by viral potential score
        valid_clips.sort(key=lambda x: x["score"], reverse=True)
        return valid_clips

clip_finder = ClipFinder()
