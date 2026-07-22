import time
from typing import Dict, Any

class QuotaTracker:
    def __init__(self):
        # Gemini Free Tier limits: 15 RPM, 1,500 RPD
        self.gemini_rpm_limit = 15
        self.gemini_rpd_limit = 1500
        self.gemini_calls = []

        # Groq Free Tier limits: 30 RPM, 14,400 RPD
        self.groq_rpm_limit = 30
        self.groq_rpd_limit = 14400
        self.groq_calls = []

    def _clean_old_calls(self):
        now = time.time()
        # Keep calls within last 24 hours
        self.gemini_calls = [t for t in self.gemini_calls if now - t < 86400]
        self.groq_calls = [t for t in self.groq_calls if now - t < 86400]

    def record_call(self, provider: str = "gemini"):
        now = time.time()
        self._clean_old_calls()
        if provider.lower() == "gemini":
            self.gemini_calls.append(now)
        elif provider.lower() == "groq":
            self.groq_calls.append(now)

    def get_stats(self) -> Dict[str, Any]:
        now = time.time()
        self._clean_old_calls()

        gemini_last_min = sum(1 for t in self.gemini_calls if now - t < 60)
        gemini_last_day = len(self.gemini_calls)

        groq_last_min = sum(1 for t in self.groq_calls if now - t < 60)
        groq_last_day = len(self.groq_calls)

        return {
            "gemini": {
                "rpm_used": gemini_last_min,
                "rpm_limit": self.gemini_rpm_limit,
                "rpd_used": gemini_last_day,
                "rpd_limit": self.gemini_rpd_limit,
                "percent_day": round((gemini_last_day / self.gemini_rpd_limit) * 100, 1),
            },
            "groq": {
                "rpm_used": groq_last_min,
                "rpm_limit": self.groq_rpm_limit,
                "rpd_used": groq_last_day,
                "rpd_limit": self.groq_rpd_limit,
                "percent_day": round((groq_last_day / self.groq_rpd_limit) * 100, 1),
            },
            "whisper_local": {
                "status": "Unlimited (Local)",
                "used": "N/A"
            }
        }

    def wait_if_rate_limited(self, provider: str = "gemini"):
        now = time.time()
        self._clean_old_calls()
        if provider.lower() == "gemini":
            last_min = [t for t in self.gemini_calls if now - t < 60]
            if len(last_min) >= self.gemini_rpm_limit:
                sleep_time = 60 - (now - last_min[0]) + 1
                if sleep_time > 0:
                    time.sleep(sleep_time)

quota_tracker = QuotaTracker()
