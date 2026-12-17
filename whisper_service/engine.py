"""Settings and transcription for the local Whisper service."""
import io
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env(path=ROOT / ".env"):
    """Read WHISPER_* lines from .env. Other values, including API keys, are ignored."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, sep, value = line.partition("=")
        if sep and name.strip().startswith("WHISPER_"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def flag(value):
    return str(value).lower() in ("1", "true", "yes", "on")


def settings(env=os.environ):
    return {
        "model": env.get("WHISPER_MODEL") or "small",
        "device": env.get("WHISPER_DEVICE") or "cpu",
        "compute_type": env.get("WHISPER_COMPUTE") or "int8",
        "port": int(env.get("WHISPER_PORT") or 8790),
        # Empty means detect. Forcing "en" would turn Hindi into English.
        "language": env.get("WHISPER_LANGUAGE") or None,
        "multilingual": flag(env.get("WHISPER_MULTILINGUAL") or "true"),
        "beam_size": int(env.get("WHISPER_BEAM") or 5),
        "word_timestamps": flag(env.get("WHISPER_WORD_TIMESTAMPS") or "true"),
        # Off by default: a prompt full of fillers can make Whisper add them.
        "prompt": env.get("WHISPER_PROMPT") or None,
    }


def options(config, language):
    return {
        "task": "transcribe",  # never "translate"
        "language": language,
        "multilingual": config["multilingual"] and language is None,
        "beam_size": config["beam_size"],
        "word_timestamps": config["word_timestamps"],
        "initial_prompt": config["prompt"],
        "condition_on_previous_text": False,
        "vad_filter": False,  # voice filtering can cut quiet words
    }


def ms(seconds):
    return int(round(seconds * 1000))


def run(model, audio, config, language):
    segments, info = model.transcribe(io.BytesIO(audio), **options(config, language))
    out_segments, out_words = [], []
    for segment in segments:  # a generator: the work happens here
        out_segments.append({
            "text": segment.text.strip(),
            "startMs": ms(segment.start),
            "endMs": ms(segment.end),
            "avgLogprob": round(segment.avg_logprob, 4),
            "noSpeechProb": round(segment.no_speech_prob, 4),
        })
        for word in segment.words or []:
            out_words.append({
                "word": word.word.strip(),
                "startMs": ms(word.start),
                "endMs": ms(word.end),
                "probability": round(word.probability, 4),
            })
    return {
        "text": " ".join(s["text"] for s in out_segments).strip(),
        "words": out_words,
        "segments": out_segments,
        "language": info.language,
        "languageProbability": round(info.language_probability, 4),
    }


def transcribe(model, audio, config):
    result = run(model, audio, config, config["language"])
    # Hindi speech is sometimes detected as Urdu or another language and then
    # written in that script. Decode again as Hindi.
    urdu_script = re.search("[\u0600-\u06ff]", result["text"])
    if config["language"] is None and (result["language"] not in ("en", "hi") or urdu_script):
        result = run(model, audio, config, "hi")
    return result
