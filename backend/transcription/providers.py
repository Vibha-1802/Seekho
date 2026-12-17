"""Sarvam REST and local faster-whisper."""
import asyncio
import importlib.util
import sys
from urllib.parse import urlencode

import httpx

from .. import audio
from ..settings import ROOT

SARVAM_REST = "https://api.sarvam.ai/speech-to-text"
SARVAM_WS = "wss://api.sarvam.ai/speech-to-text-realtime/ws"
REST_LIMIT_MS = 29_900  # the REST endpoint takes under 30 seconds

sys.path.insert(0, str(ROOT / "whisper_service"))


def stream_url(base, language):
    return f"{base}?" + urlencode({
        "model": "saaras:v4", "language_code": language, "mode": "codemix", "stream_type": "balanced",
        "encoding": "linear16", "sample_rate": "16000", "silence_duration_ms": "600", "return_timestamps": "true"})


def sarvam_engine(key, language, mode, client):
    async def run(wav):
        if audio.duration_ms(wav) > REST_LIMIT_MS:
            wav = audio.clip(wav, 0, REST_LIMIT_MS)
        response = await client.post(
            SARVAM_REST, headers={"api-subscription-key": key},
            data={"model": "saaras:v4", "mode": mode, "language_code": language, "timestamp_granularity": "word"},
            files={"file": ("speech.wav", wav, "audio/wav")}, timeout=20)
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text[:200]}")
        data = response.json()
        ms = lambda v: None if v is None else round(v * 1000)
        return {"text": data.get("transcript") or "", "segments": [],
                "words": [{"word": w.get("text") or w.get("word"), "startMs": ms(w.get("start")), "endMs": ms(w.get("end"))}
                          for w in data.get("words") or []]}
    return run


class LocalWhisper:
    """faster-whisper inside this process. The model loads once, on first use or startup."""

    def __init__(self):
        self.model = None
        self.lock = asyncio.Lock()

    @staticmethod
    def installed():
        return importlib.util.find_spec("faster_whisper") is not None

    def load(self):
        from engine import settings
        if self.model is None:
            from faster_whisper import WhisperModel
            config = settings()
            print(f"Loading Whisper '{config['model']}' (first run downloads it)…")
            self.model = WhisperModel(config["model"], device=config["device"], compute_type=config["compute_type"])
            print("Whisper is ready.")

    async def __call__(self, wav):
        from engine import settings, transcribe
        async with self.lock:
            def work():
                self.load()
                return transcribe(self.model, wav, settings())
            return await asyncio.to_thread(work)


def make_client():
    return httpx.AsyncClient()


def openai_engine(key, model, language, client):
    """Optional paid Whisper (WHISPER_BACKEND=openai)."""
    async def run(wav):
        data = {"model": model, "prompt": "Hinglish. हाँ, so, मतलब, actually, ठीक है।"}
        if language:
            data["language"] = language
        if model == "whisper-1":
            data |= {"response_format": "verbose_json", "timestamp_granularities[]": ["word", "segment"]}
        response = await client.post("https://api.openai.com/v1/audio/transcriptions",
                                     headers={"Authorization": f"Bearer {key}"}, data=data,
                                     files={"file": ("speech.wav", wav, "audio/wav")}, timeout=20)
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text[:200]}")
        body = response.json()
        ms = lambda v: None if v is None else round(v * 1000)
        return {"text": (body.get("text") or "").strip(), "language": body.get("language"),
                "words": [{"word": w["word"], "startMs": ms(w.get("start")), "endMs": ms(w.get("end"))} for w in body.get("words") or []],
                "segments": [{"text": s["text"].strip(), "startMs": ms(s["start"]), "endMs": ms(s["end"])} for s in body.get("segments") or []]}
    return run
