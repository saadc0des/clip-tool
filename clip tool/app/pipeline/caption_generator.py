import json
from typing import Dict, Any
import google.generativeai as genai
from app.core.config import config
from app.core.quota_tracker import quota_tracker

class CaptionGenerator:
    def generate_human_captions_and_metadata(
        self, clip_title: str, clip_transcript: str, hook: str, reasoning: str, api_key: str = "", provider: str = "gemini"
    ) -> Dict[str, Any]:
        """
        Generates human-sounding viral captions and platform-specific metadata packages.
        """
        effective_key = api_key or config.GEMINI_API_KEY or config.GROQ_API_KEY

        if effective_key:
            try:
                if config.GEMINI_API_KEY or (api_key and provider == "gemini"):
                    return self._generate_with_gemini(clip_title, clip_transcript, hook, effective_key)
                else:
                    return self._generate_with_groq(clip_title, clip_transcript, hook, effective_key)
            except Exception as e:
                print(f"[CaptionGenerator] API generation failed: {e}. Using human template fallback.")

        return self._generate_human_fallback(clip_title, clip_transcript, hook)

    def _generate_with_gemini(self, title: str, transcript: str, hook: str, api_key: str) -> Dict[str, Any]:
        quota_tracker.wait_if_rate_limited("gemini")
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-1.5-flash")

        prompt = f"""
You are an authentic content creator writing viral captions for a podcast clip page.

RULES FOR HUMAN CAPTION:
- Must sound like a real human typed it on their phone (mostly lowercase, casual, conversational).
- NEVER use generic AI phrases: NO "Let's dive in", NO "In this video...", NO "Check this out!".
- DO NOT summarize the clip or explain the obvious.
- DO NOT stuff hashtags into the main caption text.
- Use a relatable question, bold statement, or reaction-bait hook.
- Maximum 1-2 short sentences. Maximum 1 subtle emoji if needed.

RULES FOR METADATA:
1. YouTube Shorts: Title (front-loaded curiosity + keyword, max 60 chars), Description, Tags (comma separated).
2. Instagram Reels: Caption (relatable callout), Hashtag set (mix of 5 broad + 5 niche tags).
3. TikTok: Caption (shorter, punchier, 1 line), Hashtags (TikTok-specific trending style).

Clip Hook: {hook}
Clip Summary: {title}
Transcript Excerpt: {transcript[:500]}

Return ONLY a JSON object:
{{
  "human_caption": "wait did he actually just say this...",
  "youtube_shorts": {{
    "title": "When you realize how AI actually works 😳",
    "description": "Full conversation link in bio. Subscribe for daily clips.",
    "tags": ["shorts", "tech", "podcast", "ai", "mindset"]
  }},
  "instagram_reels": {{
    "caption": "wait did he actually just say this...",
    "hashtags": ["#podcastclips", "#mindsetshift", "#relatable", "#deepthoughts", "#dailyclips"],
    "alt_text": "Short vertical video clip discussing key insights."
  }},
  "tiktok": {{
    "caption": "nobody talks about this part.",
    "hashtags": ["#fyp", "#viral", "#podcast", "#truth", "#storytime"]
  }}
}}
"""
        response = model.generate_content(prompt)
        quota_tracker.record_call("gemini")
        
        raw_text = response.text.strip()
        if "```json" in raw_text:
            raw_text = raw_text.split("```json")[1].split("```")[0].strip()
        elif "```" in raw_text:
            raw_text = raw_text.split("```")[1].split("```")[0].strip()

        return json.loads(raw_text)

    def _generate_with_groq(self, title: str, transcript: str, hook: str, api_key: str) -> Dict[str, Any]:
        from groq import Groq
        quota_tracker.wait_if_rate_limited("groq")
        client = Groq(api_key=api_key)

        prompt = f"Write human-sounding UGC caption and Shorts/Reels/TikTok metadata for this clip: {title}. Hook: {hook}. Return JSON only."
        completion = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
        )
        quota_tracker.record_call("groq")
        raw_text = completion.choices[0].message.content.strip()

        if "```json" in raw_text:
            raw_text = raw_text.split("```json")[1].split("```")[0].strip()
        elif "```" in raw_text:
            raw_text = raw_text.split("```")[1].split("```")[0].strip()

        return json.loads(raw_text)

    def _generate_human_fallback(self, title: str, transcript: str, hook: str) -> Dict[str, Any]:
        """Human-sounding fallback templates"""
        clean_hook = hook.lower().replace(".", "").replace("!", "") if hook else title.lower()
        return {
            "human_caption": f"wait until you hear this part... {clean_hook[:40]}",
            "youtube_shorts": {
                "title": f"{title[:50]} 😳 #shorts",
                "description": "Watch full episode for more context. Subscribe for daily short-form content.",
                "tags": ["shorts", "podcast", "viral", "clips", "trending"]
            },
            "instagram_reels": {
                "caption": f"wait until you hear this part... {clean_hook[:40]}",
                "hashtags": ["#reels", "#podcastclips", "#viralreels", "#mindset", "#dailyclips"],
                "alt_text": "Vertical video clip of speaker discussing key topic."
            },
            "tiktok": {
                "caption": f"still thinking about this.",
                "hashtags": ["#fyp", "#viral", "#podcast", "#storytime", "#mindblown"]
            }
        }

caption_generator = CaptionGenerator()
