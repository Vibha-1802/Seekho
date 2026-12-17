import asyncio
import json
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import audio
from backend.app import create_app
from backend.settings import ROOT, config
from backend.storage import Store
from backend.transcription.pipeline import transcribe_recording

from .helpers import FakeLLM, labels, wav


def said(text, probability=None, times=True):
    return {"text": text, "words": [{"word": w, "startMs": i * 400 if times else None,
                                     "endMs": i * 400 + 300 if times else None,
                                     **({} if probability is None else {"probability": probability})}
                                    for i, w in enumerate(text.split())]}


def engine(full, clip=None):
    async def run(data):
        return full if len(data) >= len(wav()) else (clip or {"text": "", "words": []})
    return run


def both(sarvam, whisper, data=None, **kw):
    return asyncio.run(transcribe_recording(data or wav(), {"sarvam": sarvam, "whisper": whisper}, **kw))


async def broken(_data):
    raise RuntimeError("down")


def test_am_um():
    r = both(engine(said("I um live in Jaipur and I like reading.")),
             engine(said("I am live in Jaipur and I like reading books.", 0.95)))
    assert r["reconciled_transcript"] == "I am live in Jaipur and I like reading books."
    unsure = both(engine(said("I um here")), engine(said("I am here", 0.95)))
    assert unsure["unresolved_segments"][0]["options"] == ["um", "am"]


def test_silent_noisy_single_failed_and_missing_times():
    silent = both(broken, broken, wav(2000, 0))
    assert silent["status"] == "silent" and silent["reconciled_transcript"] == ""
    noisy = both(engine(said("hello there")), engine(said("hello there", 0.1)))
    assert noisy["reconciled_transcript"] == "hello there"
    single = both(broken, engine(said("hi there", 0.9)))
    assert not single["cross_verified"] and single["aligned_tokens"][0]["status"] == "single_source"
    assert both(broken, broken)["status"] == "failed"
    untimed = both(engine(said("I um here", times=False)), engine(said("I am here", 0.95, times=False)))
    assert untimed["aligned_tokens"][1]["startMs"] is None


def test_romanised_and_devanagari_agree():
    r = both(engine(said("मुझे cricket खेलना अच्छा लगता है")), engine(said("mujhe cricket khelna achha lagta hai", 0.95)))
    assert r["agreement_statistics"]["agreement"] == 1


def test_disputed_filler_is_uncertain_and_confirming_it_changes_only_the_transcript():
    from backend.analysis.orchestrator import analyse
    r = both(engine(said("I um here now")), engine(said("I am here now", 0.95)))
    record = {"transcription": r, "wav": wav(), "speech": [(0.0, 1.6)], "duration": 8.0}
    store = Store(":memory:")
    go = lambda **kw: asyncio.run(analyse(record, store, "x", {"f": FakeLLM({"token_labels": labels("I am here now")})}, **kw))
    before = go()
    assert before["mathematical_speech_analysis"]["metrics"]["filled_pauses"]["uncertain"] == 1
    after = go(answers={"1": "am"})
    assert after["transcription_metadata"]["transcript_used"] == "I am here now"
    assert after["mathematical_speech_analysis"]["metrics"]["filled_pauses"]["uncertain"] == 0
    same = "speech_duration"
    assert after["mathematical_speech_analysis"]["metrics"][same] == before["mathematical_speech_analysis"]["metrics"][same]
    assert after["attempt_id"] == before["attempt_id"] and len(store.history("x")) == 1


def test_real_vad_keeps_the_original_timeline():
    clip = ROOT / "public/audio/didi/gentle/introduction.mp3"
    if not clip.exists():
        pytest.skip("no generated voice clip")
    import shutil
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg is not installed")
    import numpy as np
    speech = audio.decode(clip.read_bytes())
    padded = np.concatenate([np.zeros(32000, "<i2"), speech, np.zeros(16000, "<i2")])
    found = audio.speech_intervals(padded, config("thresholds"))
    assert 1.9 < found[0][0] < 2.4 and found[-1][1] < 2.2 + speech.size / 16000
    assert audio.speech_intervals(np.zeros(32000, "<i2"), config("thresholds")) == []


def test_corrupt_audio():
    with pytest.raises(audio.AudioError):
        audio.decode(b"not audio at all")


def client(llm=None, store=None, cross_check=False):
    class Reply:
        status_code, text = 200, ""

        def json(self):
            return {"transcript": "I am fine today", "words": [], "audios": ["aGk="]}

    class Http:
        calls = []

        async def post(self, url, **kw):
            self.calls.append((url, kw))
            return Reply()

    http = Http()
    env = {"SARVAM_API_KEY": "secret-key", "WHISPER_OFF": "1", **({"CROSS_CHECK": "1"} if cross_check else {})}
    app = create_app(env=env, client=http,
                     store=store or Store(":memory:"), llm={"f": llm or FakeLLM({"upgraded_answer": "I am fine today."})})
    return TestClient(app), http


def test_routes_end_to_end_and_key_stays_on_the_server():
    api, http = client()
    me = {"x-session-id": "s1", "x-learner-id": "l1"}
    assert api.get("/health").json() == {"sarvam": True, "whisper": False, "llm": ["f"], "cross_check": False}
    first = api.post("/reconcile", content=wav(), headers={**me, "content-type": "audio/wav"})
    assert first.status_code == 200 and "secret-key" not in first.text
    assert http.calls[0][1]["data"]["mode"] == "codemix"  # quick pass, like the live words
    rid = first.json()["recording_id"]
    assert api.post("/api/analyse", json={"recording_id": rid}, headers={"x-session-id": "other"}).status_code == 404
    out = api.post("/api/analyse", json={"recording_id": rid}, headers=me)
    assert out.status_code == 200, out.text
    aid = out.json()["attempt_id"]
    assert api.get(f"/api/attempts/{aid}", headers=me).status_code == 200
    assert api.get(f"/api/attempts/{aid}", headers={"x-learner-id": "l2"}).status_code == 404
    assert api.post("/api/tts", json={"attempt_id": aid, "character_id": "pari", "speed": "slow"}, headers=me).content == b"hi"
    assert api.post("/api/interaction-events", json={"type": "retry_accepted", "attempt_id": aid}, headers=me).status_code == 204
    assert api.post("/api/interaction-events", json={"type": "nonsense"}, headers=me).status_code == 400
    assert api.get("/api/progression/l1", headers=me).json()["attempt_number"] == 1
    assert api.get("/api/progression/l2", headers=me).status_code == 403
    assert api.delete(f"/api/attempts/{aid}", headers=me).status_code == 204
    assert api.get(f"/api/attempts/{aid}", headers=me).status_code == 404
    assert api.post("/api/analyse", json={"recording_id": rid}, headers=me).status_code == 404


def test_other_sites_and_bad_uploads_are_refused():
    api, _ = client()
    assert api.post("/reconcile", content=wav(), headers={"content-type": "audio/wav", "origin": "https://evil.example"}).status_code == 403
    assert api.post("/reconcile", content=b"x" * 100, headers={"content-type": "audio/wav"}).status_code in (400,)


def test_demo_runs_the_same_pipeline_and_says_it_has_no_audio():
    api, _ = client()
    out = api.post("/api/analyse", json={"demo_id": "beginner-1"}, headers={"x-learner-id": "l"}).json()
    assert out["audio_metadata"]["has_audio"] is False
    assert out["mathematical_speech_analysis"]["metrics"]["speaking_rate"]["value"] is None
    assert any("audio" in line for line in out["limitations"])


def test_stream_relay():
    import websockets
    seen, ready, port = [], threading.Event(), []

    async def fake(ws):
        seen.append(ws.request.headers["Api-Subscription-Key"])
        await ws.send(json.dumps({"event": "session.begin"}))
        async for message in ws:
            data = json.loads(message)
            if data["event"] == "end":
                await ws.send(json.dumps({"event": "transcript.final", "text": "hello", "utterance_idx": 0}))
                await ws.close()

    stop = {}

    def serve():
        async def main():
            async with websockets.serve(fake, "127.0.0.1", 0) as server:
                port.append(server.sockets[0].getsockname()[1])
                stop["loop"], stop["event"] = asyncio.get_running_loop(), asyncio.Event()
                ready.set()
                await stop["event"].wait()
        asyncio.run(main())

    threading.Thread(target=serve, daemon=True).start()
    ready.wait(5)
    class Reply:
        status_code, text = 200, ""

        def json(self):
            return {"transcript": "hello", "words": []}

    class Http:
        async def post(self, url, **kw):
            return Reply()

    llm = FakeLLM({"upgraded_answer": "Hello."})
    app = create_app(env={"SARVAM_API_KEY": "k", "WHISPER_OFF": "1", "FILLER_PASS": "0"}, client=Http(),
                     sarvam_ws=f"ws://127.0.0.1:{port[0]}", store=Store(":memory:"), llm={"f": llm})
    with TestClient(app) as api:
        stream_and_ask(api, stop, seen, llm)


def stream_and_ask(api, stop, seen, llm):
    with api.websocket_connect("/stream?session=s1&learner=l1&character=didi&tone=gentle") as ws:
        sid = ws.receive_json()["stream_id"]  # the server keeps this recording
        assert ws.receive_json()["event"] == "session.begin"
        ws.send_bytes(wav()[44:])
        ws.send_text('{"event":"end"}')
        assert ws.receive_json()["text"] == "hello"
    stop["loop"].call_soon_threadsafe(stop["event"].set)
    assert seen == ["k"]
    # Feedback was started when the stream ended: asking for it does not call the model again.
    me = {"x-session-id": "s1", "x-learner-id": "l1"}
    out = api.post("/api/analyse", json={"recording_id": sid, "confirmed_transcript": "hello"}, headers=me)
    assert out.status_code == 200 and out.json()["feedback"]["upgraded"] == "Hello."
    assert len(llm.calls) == 1
    saved = api.get(f"/api/attempts/{out.json()['attempt_id']}", headers=me).json()
    assert saved["character"] == "didi" and saved["confirmed_transcript"] == "hello"
    # Different words from what the server heard: analysed again, same attempt.
    again = api.post("/api/analyse", json={"recording_id": sid, "confirmed_transcript": "hello there"}, headers=me).json()
    assert len(llm.calls) == 2 and again["attempt_id"] == out.json()["attempt_id"]
    assert api.post("/api/analyse", json={"recording_id": sid}, headers={"x-session-id": "other"}).status_code == 404


def test_feedback_from_live_words_when_cross_check_failed():
    from fastapi.testclient import TestClient
    from backend.app import create_app
    from backend.storage import Store
    from .helpers import FakeLLM
    app = create_app({}, store=Store(":memory:"), llm={"fake": FakeLLM({})})
    with TestClient(app) as c:
        r = c.post("/api/analyse", json={"transcript": "I am Vibha. मेरा नाम Vibha है."}, headers={"X-Session-Id": "s1"})
        assert r.status_code == 200
        body = r.json()
        assert body["attempt_id"].startswith("s1-")
        assert body["mathematical_speech_analysis"]["metrics"]["speaking_rate"]["value"] is None and body["feedback"]["strength"]


def test_dev_proxy_origin_is_allowed_but_other_sites_are_not():
    from backend.app import same_origin
    assert same_origin({"origin": "http://localhost:5173", "host": "127.0.0.1:8787"})
    assert same_origin({"origin": "http://127.0.0.1:8787", "host": "127.0.0.1:8787"})
    assert not same_origin({"origin": "https://evil.example", "host": "127.0.0.1:8787"})
    assert not same_origin({"origin": "http://localhost:5173", "host": "didi.example.com"})


def test_cross_check_setting_brings_back_the_verbatim_pass():
    api, http = client(cross_check=True)
    assert api.get("/health").json()["cross_check"] is True
    api.post("/reconcile", content=wav(), headers={"x-session-id": "s", "content-type": "audio/wav"})
    assert http.calls[0][1]["data"]["mode"] == "verbatim"


def test_quick_recording_uses_the_live_words_shown_to_her():
    api, _ = client()
    me = {"x-session-id": "s1", "x-learner-id": "l1"}
    rid = api.post("/reconcile", content=wav(), headers={**me, "content-type": "audio/wav"}).json()["recording_id"]
    out = api.post("/api/analyse", json={"recording_id": rid, "confirmed_transcript": "I am fine today"}, headers=me).json()
    saved = api.get(f"/api/attempts/{out['attempt_id']}", headers=me).json()
    assert saved["confirmed_transcript"] == "I am fine today"
    assert out["audio_metadata"]["has_audio"] is True


def test_tts_speaks_segments_in_their_own_language_and_only_stored_text():
    api, http = client(FakeLLM({"upgraded_answer": "I am fine today.", "hindi": {"strength": "आपने अच्छे से बताया।"}}))
    me = {"x-session-id": "s1", "x-learner-id": "l1"}
    rid = api.post("/reconcile", content=wav(), headers={**me, "content-type": "audio/wav"}).json()["recording_id"]
    out = api.post("/api/analyse", json={"recording_id": rid, "character_id": "didi", "tone": "gentle"}, headers=me).json()
    aid = out["attempt_id"]
    segs = out["feedback"]["segments"]
    hi_index = next(i for i, s in enumerate(segs["hi"]["upgraded"]) if s["lang"] == "hi")
    en_index = next(i for i, s in enumerate(segs["hi"]["upgraded"]) if s["lang"] == "en")
    for index, language in ((hi_index, "hi-IN"), (en_index, "en-IN")):
        r = api.post("/api/tts", json={"attempt_id": aid, "character_id": "didi", "card": "upgraded", "lang": "hi", "index": index},
                     headers=me)
        assert r.status_code == 200 and r.headers["x-voice-language"] == language
        assert http.calls[-1][1]["json"]["language_code"] == language
    calls = len(http.calls)
    api.post("/api/tts", json={"attempt_id": aid, "character_id": "didi", "card": "upgraded", "lang": "hi", "index": en_index}, headers=me)
    assert len(http.calls) == calls  # cached per segment
    assert api.post("/api/tts", json={"attempt_id": aid, "character_id": "didi", "card": "upgraded", "lang": "hi", "index": 99},
                    headers=me).status_code == 404
    saved = api.get(f"/api/attempts/{aid}", headers=me).json()
    assert saved["character"] == "didi" and saved["tone"] == "gentle"
    assert api.delete("/api/learner", headers=me).status_code == 204
    assert api.get(f"/api/attempts/{aid}", headers=me).status_code == 404
