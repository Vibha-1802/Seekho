"""Runs both engines, reconciles, and returns the structured result."""
import asyncio
import hashlib
import time
import uuid

from .. import audio
from .reconcile import agreement_stats, align, disputed_spans, reconcile, to_tokens


async def _timed(engine, wav):
    if not engine:
        return {"status": "unavailable", "result": None, "ms": None, "error": None}
    started = time.perf_counter()
    try:
        result = await engine(wav)
        status, error = "ok", None
    except Exception as problem:  # one engine failing must not stop the other
        result, status, error = None, "failed", str(problem) or type(problem).__name__
    return {"status": status, "result": result, "ms": round((time.perf_counter() - started) * 1000), "error": error}


async def transcribe_recording(wav, engines, max_retries=3, cache=None, session="anon", config=""):
    """engines: {"sarvam": async (wav) -> result, "whisper": ...}; a missing one is None."""
    started = time.perf_counter()
    key = f"{session}:{hashlib.sha256(wav + config.encode()).hexdigest()}"
    if cache is not None and key in cache:
        hit = cache[key]
        return {**hit, "transcription_metadata": {**hit["transcription_metadata"], "cached": True}}

    samples = audio.decode(wav)
    total = round(samples.size / audio.RATE * 1000)
    silent = audio.has_sound(samples, 0, total) is False
    if silent:  # models invent words for silence
        skipped = {"status": "skipped", "result": None, "ms": None, "error": None}
        sarvam, whisper = skipped, skipped
    else:
        sarvam, whisper = await asyncio.gather(_timed(engines.get("sarvam"), wav), _timed(engines.get("whisper"), wav))

    a, b = to_tokens(sarvam["result"]), to_tokens(whisper["result"])
    pairs = align(a, b)
    both = sarvam["status"] == "ok" and whisper["status"] == "ok"
    spans = disputed_spans(pairs, total) if both else []
    chosen = sorted((i for i, s in enumerate(spans) if s["startMs"] is not None),
                    key=lambda i: -spans[i]["weight"])[:max_retries]
    clips, rechecks = {}, []

    async def recheck(i):
        part = audio.clip(wav, spans[i]["startMs"], spans[i]["endMs"])
        heard = await asyncio.gather(_timed(engines["sarvam"], part), _timed(engines["whisper"], part))
        clips[i] = [to_tokens(h["result"]) for h in heard if h["status"] == "ok"]
        rechecks.append({"startMs": spans[i]["startMs"], "endMs": spans[i]["endMs"],
                         "sarvam": (heard[0]["result"] or {}).get("text"),
                         "whisper": (heard[1]["result"] or {}).get("text")})

    await asyncio.gather(*(recheck(i) for i in chosen))
    aligned = reconcile(sarvam["result"], whisper["result"], pairs, spans, clips,
                        lambda s, e: audio.has_sound(samples, s, e))
    succeeded = sum(p["status"] == "ok" for p in (sarvam, whisper))
    text = " ".join(t["selected"] for t in aligned if t["selected"])

    def provider(p):
        result = p["result"] or {}
        return {"status": p["status"], "processingMs": p["ms"], "error": p["error"],
                "language": result.get("language"), "languageProbability": result.get("languageProbability")}

    raw = lambda p, field: (p["result"] or {}).get(field)
    output = {
        "recording_id": str(uuid.uuid4()),
        "audio_duration_ms": total,
        "status": "silent" if silent else "failed" if not succeeded else "ok" if text else "empty",
        "cross_verified": succeeded == 2,
        "raw_sarvam_transcript": raw(sarvam, "text"),
        "raw_whisper_transcript": raw(whisper, "text"),
        "reconciled_transcript": text,
        "learner_confirmed_transcript": None,
        "aligned_tokens": aligned,
        "disputed_segments": [{"startMs": s["startMs"], "endMs": s["endMs"], "tokenIndexes": s["indexes"],
                               "rechecked": i in chosen} for i, s in enumerate(spans)],
        "unresolved_segments": [{"tokenIndex": t["index"], "startMs": t["startMs"], "endMs": t["endMs"],
                                 "options": t.get("options"), "selected": t["selected"]}
                                for t in aligned if t["uncertain"]],
        "provider_segments": {"sarvam": raw(sarvam, "segments") or None, "whisper": raw(whisper, "segments") or None},
        "provider_words": {"sarvam": raw(sarvam, "words") or None, "whisper": raw(whisper, "words") or None},
        "agreement_statistics": agreement_stats(a, b, aligned, len(spans)),
        "transcription_metadata": {
            "providers": {"sarvam": provider(sarvam), "whisper": provider(whisper)},
            "rechecks": rechecks, "maxRetries": max_retries,
            "totalProcessingMs": round((time.perf_counter() - started) * 1000),
            "cached": False, "thresholdsAreHeuristic": True,
        },
    }
    if cache is not None and (succeeded == 2 or silent):
        cache[key] = output
        while len(cache) > 20:
            cache.pop(next(iter(cache)))
    return output
