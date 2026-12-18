"""One FastAPI service. Same URLs and shapes as the Node server, plus /api.

    python -m uvicorn backend.app:app --port 8787
"""
import asyncio
import base64
import json
import uuid
import os
import re
import time
from contextlib import asynccontextmanager
from urllib.parse import urlparse

import numpy as np
from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from . import audio
from .analysis.nlp import english_model
from .analysis import games
from .analysis.orchestrator import analyse
from .analysis.progression import EVENT_TYPES, compute
from .llm.providers import available as llm_available
from .schema import AnalysisResponse
from .settings import ROOT, config, load_env
from .storage import Store
from .text import describe
from .transcription import providers as stt
from .transcription.pipeline import transcribe_recording
from .transcription.reconcile import align, reconcile, to_tokens

MAX_UPLOAD = 1_200_000
MAX_STREAM_BYTES = 16000 * 2 * 35
MAX_STREAMS = 8
SLOW_PACE = 0.65  # "Hear it slowly": share of the character's normal pace


LOOPBACK = {"localhost", "127.0.0.1", "[::1]", "::1"}


def same_origin(headers):
    """Only our own pages may use the keys. The dev proxy rewrites Host to 127.0.0.1,
    so a page on this computer talking to a server on this computer is allowed too."""
    origin = headers.get("origin")
    if not origin:
        return True
    host = headers.get("host") or ""
    if urlparse(origin).netloc == host:
        return True
    return urlparse(origin).hostname in LOOPBACK and urlparse(f"//{host}").hostname in LOOPBACK


def clean_id(value):
    return re.sub(r"[^\w-]", "", value or "")[:64] or "anon"


def text_transcription(text, recording_id):
    """A typed demo transcript in the same shape, with no audio or times."""
    result = {"text": text}
    tokens = reconcile(result, None, align(to_tokens(result), []))
    return {"recording_id": recording_id, "cross_verified": False, "raw_sarvam_transcript": text,
            "raw_whisper_transcript": None, "reconciled_transcript": text, "aligned_tokens": tokens,
            "agreement_statistics": {"agreement": None}, "transcription_metadata": {"providers": None}}


def create_app(env=os.environ, client=None, sarvam_ws=stt.SARVAM_WS, store=None, llm=None, static_dir=None):
    client = client or stt.make_client()
    key = (env.get("SARVAM_API_KEY") or "").strip()
    language = env.get("SARVAM_STT_LANGUAGE") or "hi-IN"
    mode = env.get("SARVAM_FINAL_MODE") or "verbatim"
    backend = env.get("WHISPER_BACKEND") or "local"
    store = store or Store(env.get("DIDI_DB") or str(ROOT / "data" / "didi.db"))
    providers = llm if llm is not None else llm_available(client, env)
    sarvam = stt.sarvam_engine(key, language, mode, client) if key else None
    local = stt.LocalWhisper()
    records, cache, streams = {}, {}, set()
    # Off by default: one quick Sarvam pass (codemix, like the live words) for timings only.
    # CROSS_CHECK=1 brings back the slower two-engine check with questions.
    cross_check = env.get("CROSS_CHECK") == "1"
    quick = stt.sarvam_engine(key, language, "codemix", client) if key else None

    def whisper_engine():
        if backend == "openai":
            openai_key = (env.get("OPENAI_API_KEY") or "").strip()
            return stt.openai_engine(openai_key, env.get("OPENAI_WHISPER_MODEL") or "whisper-1",
                                     env.get("WHISPER_LANGUAGE") or "", client) if openai_key else None
        return local if cross_check and local.installed() and env.get("WHISPER_OFF") != "1" else None

    @asynccontextmanager
    async def lifespan(_app):
        async def warm():
            try:
                await asyncio.to_thread(local.load)
            except Exception as problem:
                print(f"Whisper could not load: {problem}")
        task = asyncio.create_task(warm()) if whisper_engine() is local else None
        spacy_task = asyncio.create_task(asyncio.to_thread(english_model))
        print(f"Sarvam key: {'set' if key else 'missing'} | feedback models: {', '.join(providers) or 'none'} | "
              f"Two-engine check: {'on' if cross_check else 'off (quick)'} | Whisper: {'on' if whisper_engine() else 'off'}")
        yield
        for pending in (task, spacy_task):
            if pending:
                pending.cancel()

    app = FastAPI(title="Didi", lifespan=lifespan)

    def prune():
        limit = time.time() - config("thresholds")["session_ttl_minutes"] * 60
        for rid in [r for r, v in records.items() if v["at"] < limit]:
            del records[rid]
        for sid in [s for s in ready if s not in records and ready[s].is_set()]:
            del ready[sid]

    def guard_origin(request):
        if not same_origin(request.headers):
            raise HTTPException(403, "Origin not allowed")

    def learner_of(request):
        return clean_id(request.headers.get("x-learner-id") or request.headers.get("x-session-id"))

    async def wav_body(request):
        guard_origin(request)
        if int(request.headers.get("content-length") or 0) > MAX_UPLOAD:
            raise HTTPException(413, "Recording is too large")
        body = await request.body()
        if request.headers.get("content-type") != "audio/wav" or not 44 < len(body) <= MAX_UPLOAD:
            raise HTTPException(400, "Send WAV audio")
        try:
            audio.decode(body)
        except audio.AudioError as problem:
            raise HTTPException(400, str(problem)) from problem
        return body

    @app.get("/health")
    async def health():
        return {"sarvam": bool(key), "whisper": whisper_engine() is not None, "llm": list(providers),
                "cross_check": cross_check}

    @app.post("/transcribe")
    async def transcribe(request: Request, provider: str = "sarvam"):
        body = await wav_body(request)
        # This single-engine route keeps codemix, as the Node server did.
        engine = (whisper_engine() if provider == "whisper"
                  else stt.sarvam_engine(key, language, "codemix", client) if key else None)
        if not engine:
            raise HTTPException(503, f"{provider} is not available")
        try:
            return await engine(body)
        except Exception as problem:
            print(f"{provider} transcription failed: {problem}")
            raise HTTPException(502, str(problem)) from problem

    @app.post("/reconcile")
    async def reconcile_route(request: Request):
        body = await wav_body(request)
        session = clean_id(request.headers.get("x-session-id"))
        prune()
        engines = {"sarvam": sarvam, "whisper": whisper_engine()} if cross_check else {"sarvam": quick, "whisper": None}
        result = await transcribe_recording(
            body, engines,
            max_retries=max(0, int(env.get("RECONCILE_MAX_RETRIES") or 3)) if cross_check else 0,
            cache=cache, session=session,
            config=json.dumps([cross_check, language, mode, backend, env.get("WHISPER_MODEL"), env.get("WHISPER_LANGUAGE")]))
        records[result["recording_id"]] = {"transcription": result, "wav": body, "session": session, "at": time.time()}
        if not cross_check and key and env.get("FILLER_PASS", "1") != "0" and result.get("status") == "ok":
            # Filler evidence only: runs after the reply, never changes or delays the shown transcript.
            records[result["recording_id"]]["verbatim_task"] = asyncio.create_task(verbatim_fillers(body))
        return result

    async def verbatim_fillers(wav):
        out = await stt.sarvam_engine(key, language, "verbatim", client)(wav)
        words = [w for w in (out.get("text") or "").split() if describe(w)["filler"]]
        return {"count": len(words), "words": words[:12]}

    @app.delete("/reconcile", status_code=204)
    async def forget(request: Request):
        guard_origin(request)
        session = clean_id(request.headers.get("x-session-id"))
        for rid in [r for r, v in records.items() if v["session"] == session]:
            del records[rid]
        for k in [k for k in cache if k.startswith(f"{session}:")]:
            del cache[k]
        return Response(status_code=204)

    @app.post("/api/analyse")
    async def analyse_route(request: Request):
        guard_origin(request)
        body = await request.json()
        learner = learner_of(request)
        prune()
        demo_id = body.get("demo_id")
        if demo_id:
            demos = json.loads((ROOT / "src/data/demoTranscripts.json").read_text(encoding="utf-8"))
            demo = next((d for d in demos if d["id"] == demo_id), None)
            if not demo:
                raise HTTPException(404, "Unknown demo")
            learner = f"demo-{demo['learner']}-{learner}"[:64]
            record = {"transcription": text_transcription(demo["text"], f"demo-{demo_id}"), "wav": None,
                      "attempt_id": f"{learner}-{demo['attempt']}"}
        elif not body.get("recording_id") and body.get("transcript"):
            # The cross-check failed, so only the live words exist: no audio measures.
            text = str(body["transcript"])[:2000]
            record = {"transcription": text_transcription(text, "live-words"), "wav": None,
                      "attempt_id": f"{learner}-{uuid.uuid4().hex[:12]}"}
        else:
            rid = body.get("recording_id") or ""
            if rid.startswith("stream-") and rid not in records and rid in ready:
                try:  # the stream may still be closing
                    await asyncio.wait_for(ready[rid].wait(), 8)
                except asyncio.TimeoutError:
                    pass
            record = records.get(rid)
            if not record or record["session"] != clean_id(request.headers.get("x-session-id")):
                raise HTTPException(404, "This recording is no longer here. Please record again.")
            prepared = record.get("prepared")
            same = (prepared and not body.get("answers") and record.get("learner") == learner
                    and (body.get("confirmed_transcript") or record["server_text"]).strip() == record["server_text"]
                    and (body.get("provider") or "auto") == record["options"]["provider"])
            if same:
                try:
                    result = await asyncio.shield(prepared)
                    return AnalysisResponse(**result).model_dump()
                except Exception:
                    pass  # analyse again below
            elif prepared and not prepared.done():
                prepared.cancel()  # her words differ from what the server heard; the newer analysis wins
        task = record.pop("verbatim_task", None)
        if task:
            try:
                record["verbatim"] = await asyncio.wait_for(asyncio.shield(task), 3)
            except Exception as problem:
                record["verbatim_reason"] = f"verbatim pass not ready or failed: {str(problem)[:80] or 'timeout'}"
        choice = body.get("provider") or "auto"
        result = await analyse(record, store, learner, providers, answers=body.get("answers"),
                               confirmed=body.get("confirmed_transcript"), choice=choice,
                               exercise=clean_id(body.get("exercise_id") or "tell-me-about-yourself"),
                               character=clean_id(body.get("character_id") or "") or None,
                               tone=clean_id(body.get("tone") or "") or None,
                               session=clean_id(request.headers.get("x-session-id")))
        return AnalysisResponse(**result).model_dump()

    # ------------------------------------------------------------ games

    def owners_of(request):
        learner = learner_of(request)
        return [learner] + [f"demo-{name}-{learner}"[:64] for name in ("asha", "priya")]

    def owned_game(request, game_id):
        for owner in owners_of(request):
            row = store.game(clean_id(game_id or ""), owner)
            if row:
                return row, owner
        raise HTTPException(404, "No such game")

    @app.get("/api/games/next")
    async def next_game(request: Request, attempt: str = ""):
        """The next game from one recording (the given attempt, or her latest), or null.
        Used after a game ends ("Next game") and by the Meet your coach card."""
        guard_origin(request)
        for owner in owners_of(request):
            row = games.choose_offer(store, owner, clean_id(request.headers.get("x-session-id")),
                                     clean_id(attempt) if attempt else None)
            if row:
                return {"invitation": games.invitation(row, store, owner)}
        return {"invitation": None}

    @app.post("/api/games")
    async def game_content(request: Request):
        """Content for one offered game of a stored attempt. Built once, then reused."""
        guard_origin(request)
        body = await request.json()
        row, owner = owned_game(request, body.get("game_id"))
        if not row["content"]:
            attempt = store.attempt(row["attempt"], owner) or {}
            transcript = attempt.get("confirmed_transcript") or attempt.get("reconciled_transcript") or ""
            content = await games.build_content(row["game"], row["source"], row["level"], transcript, providers)
            store.update_game(row["id"], owner, content=content)
            row = store.game(row["id"], owner)
        place = games.invitation(row, store, owner)
        return {"game_id": row["id"], "status": row["status"], "attempt": row["attempt"],
                "position": place["position"], "total": place["total"], **row["content"]}

    @app.post("/api/games/{game_id}/status", status_code=204)
    async def game_status(game_id: str, request: Request):
        """later (Maybe later, not offered again this session) | playing | done | skipped."""
        guard_origin(request)
        body = await request.json()
        status = body.get("status")
        if status not in ("later", "playing", "done", "skipped"):
            raise HTTPException(400, "status must be later, playing, done or skipped")
        row, owner = owned_game(request, game_id)
        store.update_game(row["id"], owner, status=status, session=clean_id(request.headers.get("x-session-id")))
        kind = {"done": "game_completed", "skipped": "game_skipped", "playing": "game_started"}.get(status)
        if kind:  # separate from exercise_completed, which is the main answer
            store.add_event(owner, row["attempt"], kind, {"strategy": row["game"]})
        return Response(status_code=204)

    @app.post("/api/games/check")
    async def game_check(request: Request, game_id: str, round: int, step: str = ""):
        """One spoken round. The target is read from the stored game, never from the browser. Audio stays in memory."""
        body = await wav_body(request)
        row, owner = owned_game(request, game_id)
        content = row["content"]
        if not content or not 0 <= round < len(content["rounds"]):
            raise HTTPException(404, "No such round")
        r = games.round_target(content, round, int(step) if step.isdigit() else step or None)
        heard = ""
        try:
            out = await stt.sarvam_engine(key, language, "codemix", client)(body) if key else None
            heard = (out or {}).get("text") or ""
        except Exception as problem:
            print(f"game transcription failed: {problem}")
        result = games.check(r, heard)
        if r["check"] == "open" and result["caught"]:
            judged = await games.llm_open_check(providers, games.open_question(r), heard)
            if judged is not None:
                result.update(ok=judged and games.latin(heard), detail={**result["detail"], "llm_check": judged})
        result["message"], result["message_hi"] = games.message(result, r)
        rounds = row["rounds"] or []
        rounds.append({"round": round, "step": step, "ok": result["ok"], "heard": heard, "at": time.time()})
        store.update_game(row["id"], owner, rounds=rounds[-40:])
        return result

    @app.get("/api/attempts/{attempt_id}")
    async def get_attempt(attempt_id: str, request: Request):
        guard_origin(request)
        found = store.attempt(attempt_id, learner_of(request))
        if not found:
            raise HTTPException(404, "No such attempt")
        return found

    @app.delete("/api/attempts/{attempt_id}", status_code=204)
    async def delete_attempt(attempt_id: str, request: Request):
        guard_origin(request)
        learner = learner_of(request)
        owners = [learner] + [f"demo-{name}-{learner}"[:64] for name in ("asha", "priya")]
        if not any(store.delete_attempt(attempt_id, owner) for owner in owners):
            raise HTTPException(404, "No such attempt")
        for rid in [r for r, v in records.items() if v.get("attempt_id") == attempt_id]:
            del records[rid]
        session = clean_id(request.headers.get("x-session-id"))
        for k in [k for k in cache if k.startswith(f"{session}:")]:
            del cache[k]
        return Response(status_code=204)

    @app.get("/api/progression/{learner_id}")
    async def progression_route(learner_id: str, request: Request):
        guard_origin(request)
        if clean_id(learner_id) != learner_of(request):
            raise HTTPException(403, "Not your data")
        history = store.history(learner_of(request))
        if not history:
            return compute([], {}, [], config("thresholds")["similarity_threshold"])
        return compute(history[:-1], history[-1], store.events(learner_of(request)), config("thresholds")["similarity_threshold"])

    @app.post("/api/interaction-events", status_code=204)
    async def interaction(request: Request):
        guard_origin(request)
        body = await request.json()
        if body.get("type") not in EVENT_TYPES:
            raise HTTPException(400, f"type must be one of {', '.join(EVENT_TYPES)}")
        data = {k: str(body[k])[:80] for k in ("strategy", "concept_id", "hint_type", "level") if body.get(k)}
        store.add_event(learner_of(request), clean_id(body.get("attempt_id")), body["type"], data)
        return Response(status_code=204)

    voice_cache = {}

    @app.post("/api/tts")
    async def speak(request: Request):
        """Reads one stored card segment aloud. Only text the server produced can be spoken.

        English segments use en-IN and Hindi segments hi-IN, with the character's Bulbul speaker.
        Without a card, reads the upgraded answer (the older call)."""
        guard_origin(request)
        body = await request.json()
        learner = learner_of(request)
        owners = [learner] + [f"demo-{name}-{learner}"[:64] for name in ("asha", "priya")]
        attempt = next((a for a in (store.attempt(body.get("attempt_id"), o) for o in owners) if a), None)
        if not attempt and not body.get("game_id"):
            raise HTTPException(404, "Nothing to read aloud")
        if body.get("game_id"):
            row, _ = owned_game(request, body["game_id"])
            rounds = (row["content"] or {}).get("rounds", [])
            index = body.get("round")
            if not isinstance(index, int) or not 0 <= index < len(rounds):
                raise HTTPException(404, "Nothing to read aloud")
            step = str(body.get("step") or "")
            r = games.round_target(row["content"], index, int(step) if step.isdigit() else step or None)
            part = body.get("part")
            text = {"target": r.get("target"), "reason": r.get("reason_hi") if body.get("lang") == "hi" else r.get("reason_en"),
                    "question": r.get("question")}.get(part)
            lang = "hi" if part == "reason" and body.get("lang") == "hi" else "en"
            slow = body.get("speed") == "slow" and part == "target"
            attempt = {"feedback": {}}
        elif body.get("card"):
            items = (attempt["feedback"].get("segments") or {}).get(body.get("lang"), {}).get(body["card"], [])
            index = body.get("index")
            if not isinstance(index, int) or not 0 <= index < len(items):
                raise HTTPException(404, "Nothing to read aloud")
            text, lang = items[index]["text"], items[index]["lang"]
            slow = body.get("speed") == "slow" and items[index]["role"] == "target"
        else:
            text, lang, slow = attempt["feedback"].get("upgraded"), "en", body.get("speed") == "slow"
        voices = json.loads((ROOT / "src/data/voices.json").read_text(encoding="utf-8"))
        voice = voices["characters"].get(body.get("character_id"))
        if not text or not voice or not key:
            raise HTTPException(404, "Nothing to read aloud")
        tone = voices["tones"].get(body.get("tone"), voices["tones"]["gentle"])
        # Slow is clearly slower (0.65×), never below Bulbul's lowest pace of 0.5.
        pace = round(min(2, max(0.5, tone["pace"] * voice["paceScale"] * (SLOW_PACE if slow else 1))), 2)
        language = "hi-IN" if lang == "hi" else "en-IN"
        cache_key = (text, language, voice["speaker"], pace, tone["temperature"])
        if cache_key not in voice_cache:
            response = await client.post(
                "https://api.sarvam.ai/text-to-speech", headers={"api-subscription-key": key}, timeout=30,
                json={"text": text[:2500], "language_code": language, "model": voices["model"], "speaker": voice["speaker"],
                      "pace": pace, "temperature": tone["temperature"],
                      "speech_sample_rate": voices["sampleRate"], "output_audio_codec": voices["codec"]})
            if response.status_code >= 400 or not response.json().get("audios"):
                raise HTTPException(502, "Voice is not available")
            if len(voice_cache) > 200:
                voice_cache.pop(next(iter(voice_cache)))
            voice_cache[cache_key] = base64.b64decode(response.json()["audios"][0])
        return Response(voice_cache[cache_key], media_type="audio/mpeg", headers={"X-Voice-Language": language})

    @app.delete("/api/learner", status_code=204)
    async def delete_everything(request: Request):
        """"Delete all my recordings": every attempt, event and comparison for this learner."""
        guard_origin(request)
        learner = learner_of(request)
        store.delete_learner(learner)
        for name in ("asha", "priya"):
            store.delete_learner(f"demo-{name}-{learner}"[:64])
        session = clean_id(request.headers.get("x-session-id"))
        for rid in [r for r, v in records.items() if v.get("session") == session]:
            del records[rid]
        return Response(status_code=204)

    ready = {}  # stream id -> asyncio.Event, set once the stream's record exists

    async def prepare(sid, options):
        """Runs in the background as soon as she stops: timings pass, filler pass, then the full analysis.
        "Get my feedback" then only waits for whatever is still left."""
        record = records[sid]
        started = time.perf_counter()
        try:
            async def timings():
                result = await transcribe_recording(record["wav"], {"sarvam": quick, "whisper": None}, max_retries=0,
                                                    cache=cache, session=record["session"],
                                                    config=json.dumps(["stream", language]))
                if result.get("status") == "ok":
                    record["transcription"] = result

            async def fillers():
                if env.get("FILLER_PASS", "1") == "0":
                    return
                try:
                    record["verbatim"] = await asyncio.wait_for(verbatim_fillers(record["wav"]), 15)
                except Exception as problem:
                    record["verbatim_reason"] = f"verbatim pass failed: {str(problem)[:80]}"

            # Both Sarvam passes at the same time, not one after the other.
            await asyncio.gather(timings(), fillers())
            passes = round(time.perf_counter() - started, 1)
            out = await analyse(record, store, options["learner"], providers, confirmed=record["server_text"],
                                choice=options["provider"], character=options["character"], tone=options["tone"],
                                session=record["session"])
            print(f"Feedback ready in the background {round(time.perf_counter() - started, 1)} s after the stream ended "
                  f"(Sarvam passes {passes} s, analysis {round(time.perf_counter() - started - passes, 1)} s)")
            return out
        except Exception as problem:
            print(f"Background feedback failed: {problem}")
            raise

    def finish_stream(sid, pcm, segments, options):
        """The recording as the server heard it, kept in memory like an uploaded one."""
        text = " ".join(segments[k] for k in sorted(segments)).strip()
        if not pcm or not text:
            return
        records[sid] = {"transcription": text_transcription(text, sid), "wav": audio.to_wav(np.frombuffer(bytes(pcm), dtype="<i2")),
                        "session": options["session"], "at": time.time(), "server_text": text,
                        "learner": options["learner"], "options": options}
        if not cross_check:
            records[sid]["prepared"] = asyncio.create_task(prepare(sid, options))
        ready.setdefault(sid, asyncio.Event()).set()

    @app.websocket("/stream")
    async def stream(browser: WebSocket):
        """Browser sends binary PCM16 and {"event":"end"}. Sarvam's messages go back unchanged.
        The server also keeps the audio and the final words, so feedback can start the moment she stops."""
        if not same_origin(browser.headers) or len(streams) >= MAX_STREAMS:
            return await browser.close(1008)
        await browser.accept()
        q = browser.query_params
        sid = f"stream-{uuid.uuid4().hex}"
        options = {"session": clean_id(q.get("session")), "learner": clean_id(q.get("learner") or q.get("session")),
                   "character": clean_id(q.get("character") or "") or None, "tone": clean_id(q.get("tone") or "") or None,
                   "provider": q.get("provider") or "auto"}
        pcm, segments, finals = bytearray(), {}, set()
        ready[sid] = asyncio.Event()

        async def fail(message):
            try:
                await browser.send_text(json.dumps({"event": "error", "is_fatal": True, "message": message}))
                await browser.close()
            except Exception:
                pass

        if not key:
            return await fail("No API key for sarvam")
        import websockets
        token = object()
        streams.add(token)
        try:
            async with websockets.connect(stt.stream_url(sarvam_ws, language), open_timeout=8,
                                          additional_headers={"Api-Subscription-Key": key}) as upstream:
                async def send_audio(chunk):
                    await upstream.send(json.dumps({"event": "audio_input", "audio": base64.b64encode(chunk).decode()}))

                async def up():
                    received = 0
                    while True:
                        message = await browser.receive()
                        if message["type"] == "websocket.disconnect":
                            return
                        if message.get("bytes"):
                            received += len(message["bytes"])
                            if received > MAX_STREAM_BYTES:
                                return await fail("Too much audio")
                            pcm.extend(message["bytes"])
                            await send_audio(message["bytes"])
                        elif '"end"' in (message.get("text") or ""):
                            for _ in range(10):  # silence closes the last sentence
                                await send_audio(bytes(3200))
                            await upstream.send(json.dumps({"event": "flush"}))
                            await upstream.send(json.dumps({"event": "end"}))

                async def down():
                    await browser.send_text(json.dumps({"event": "didi.stream", "stream_id": sid}))
                    try:
                        async for message in upstream:
                            text = message if isinstance(message, str) else message.decode()
                            try:
                                event = json.loads(text)
                                if event.get("event") in ("transcript.final", "transcript.partial") and event.get("text") is not None:
                                    i = event.get("utterance_idx", len(segments))
                                    if event["event"] == "transcript.final" or i not in finals:
                                        segments[i] = event["text"]
                                    if event["event"] == "transcript.final":
                                        finals.add(i)
                                elif event.get("event") == "session.end":
                                    finish_stream(sid, pcm, segments, options)
                            except (ValueError, AttributeError):
                                pass
                            await browser.send_text(text)
                    except websockets.ConnectionClosed:
                        pass
                    if sid not in records:
                        finish_stream(sid, pcm, segments, options)
                    if upstream.close_code not in (None, 1000, 1005):
                        return await fail(f"Sarvam closed the stream ({upstream.close_code})")
                    await browser.close()

                tasks = [asyncio.create_task(up()), asyncio.create_task(down())]
                done, pending = await asyncio.wait(tasks, timeout=60, return_when=asyncio.FIRST_COMPLETED)
                for task in pending:
                    task.cancel()
                if sid not in records:  # she closed first: keep what was heard anyway
                    finish_stream(sid, pcm, segments, options)
                if not done:
                    await fail("Stream time limit reached")
        except (WebSocketDisconnect, RuntimeError):
            pass
        except Exception as problem:
            print(f"Sarvam stream failed: {problem}")
            await fail(str(problem))
        finally:
            streams.discard(token)

    if static_dir and static_dir.exists():
        app.mount("/", StaticFiles(directory=static_dir, html=True))
    return app


load_env()
app = create_app(static_dir=ROOT / "dist")
