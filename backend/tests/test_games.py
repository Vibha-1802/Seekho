"""Game selection, content, checking, pending games and storage."""
import asyncio
import json

from fastapi.testclient import TestClient

from backend.analysis import games
from backend.analysis.compare import contains
from backend.app import create_app
from backend.storage import Store

from .helpers import FakeLLM, run, wav

SVA = {"category": "subject_verb_agreement", "concept_id": "sva_3rd", "original": "My father work in a bank",
       "suggested": "My father works in a bank", "explanation": "With he or she, add s: works."}
TENSE = {"category": "tense", "concept_id": "past_go", "original": "Yesterday I go to college",
         "suggested": "Yesterday I went to college", "explanation": "Yesterday is in the past: went."}
PREP = {"category": "prepositions", "concept_id": "live_in", "original": "I live Gujarat", "suggested": "I live in Gujarat",
        "explanation": "Use in before a place."}
TEXT = "My father work in a bank. Yesterday I go to college. I live Gujarat. मुझे cooking पसंद है"
THOUGHT = {"topic": "interests", "original": "मुझे cooking पसंद है", "meaning": "I like cooking", "language": "hindi"}


def analysed(store=None, learner="one", text=TEXT, patterns=(SVA, TENSE, PREP), thoughts=(THOUGHT,), session="s1", **llm):
    return run(text, {"patterns": list(patterns), "thoughts": list(thoughts), **llm}, store=store or Store(":memory:"),
               learner=learner, session=session)


def test_selection_groups_by_game_and_ranks():
    r = analysed()
    chosen = [g["game"] for g in r["games"]["selected"]]
    assert len(chosen) == 3 and set(chosen) <= {"family_group_chat", "time_post_office", "lost_and_found", "language_backpack"}
    top = r["games"]["selected"][0]
    assert top["rank"] == 3 * top["affects_communication"] + min(top["count"], 3) + top["seen_before"]
    assert r["games"]["level"] == "beginner"


def test_uncertain_evidence_is_skipped():
    found, skipped = games.find({"pauses": []}, [], [], [], [{
        "id": "x", "category": "tense", "count": 1, "uncertainty": True, "status": "unresolved", "occurrences": []}],
        [], None, None, games.config("games"), False)
    assert "time_post_office" not in found and skipped[0]["game"] == "time_post_office"


def toks(text):
    from backend.text import describe, tokenize
    return [{"i": i, "text": w, "filler": describe(w)["filler"], "uncertain": False, "script": describe(w)["script"],
             "key": describe(w)["key"]} for i, w in enumerate(tokenize(text))]


def test_nonsense_answers_get_try_again_not_a_game():
    tokens = toks("देता। Hi. Don't. 9. What? तो")
    sentences = [{"start": i, "end": i} for i in range(len(tokens))]
    check = games.understandable(tokens, sentences, {})
    assert not check["understood"]
    picked = games.select({"pauses": [{"previous_i": 1, "duration": 3.0, "placement": "within_sentence"}]}, tokens,
                          sentences, [], [], [{"topic": "other", "original": "देता तो", "meaning": "I am giving something.",
                                               "language": "hindi"}], None, None, {}, set(), True)
    assert picked["ranked"] == [] and not picked["answer_check"]["understood"]
    assert not games.understandable(toks("I am from Jaipur and I like books"), [{"start": 0, "end": 7}],
                                    {"relevance": {"value": "no"}})["understood"]
    assert games.understandable(toks("I am from Jaipur. I like books."), [{"start": 0, "end": 3}, {"start": 4, "end": 6}],
                                {})["understood"]


def test_backpack_needs_a_real_hindi_phrase_and_one_clear_idea():
    s = games.config("games")
    thoughts = [{"topic": "other", "original": "देता। Hi. Don't. 9. What? तो",
                 "meaning": "I am giving something. Hello. Do not. Nine. What? So.", "language": "hindi"},
                {"topic": "interests", "original": "मुझे खाना बनाना पसंद है", "meaning": "I like cooking.", "language": "hindi"}]
    found, _ = games.find({"pauses": []}, [], [], [], [], thoughts, None, None, s, False)
    assert [i["english"] for i in found["language_backpack"]["source"]["items"]] == ["I like cooking."]


def test_listening_camera_needs_fast_speech_and_another_sign():
    thoughts = [{"topic": "name", "meaning": "My name is Priya", "original": "x"},
                {"topic": "hometown", "meaning": "I live in Gujarat", "original": "y"}]
    fast = {"pauses": [], "metrics": {"articulation_rate": {"value": 260}}}
    s = games.config("games")
    assert "listening_camera" not in games.find(fast, [], [], [], [], thoughts, None, None, s, True)[0]
    found = games.find(fast, [], [{"start": 0, "end": 1, "kind": "abandoned"}], [], [], thoughts, None, None, s, True)[0]
    assert "listening_camera" in found


def test_only_one_invitation_and_no_repeat_and_later_and_reload(tmp_path):
    db = str(tmp_path / "g.db")
    first = analysed(Store(db))
    invite = first["games"]["invitation"]
    rows = Store(db).games("one")
    assert sum(g["status"] == "offered" for g in rows) == 1 and len(rows) == 3
    # Pending games survive a reload (a new Store on the same file) and belong to that learner only.
    assert len(Store(db).games("one", ("pending",))) == 2 and Store(db).games("someone-else") == []
    # Maybe later: not offered again in the same session.
    store = Store(db)
    store.update_game(invite["game_id"], "one", status="later", session="s1")
    again = games.choose_offer(store, "one", "s1")
    assert again["id"] != invite["game_id"] and again["game"] != invite["game"]
    assert sum(g["status"] == "offered" for g in store.games("one")) == 1
    # A new session may offer it again later.
    assert games.choose_offer(store, "one", "s2") is not None


def test_games_from_one_recording_play_one_after_another():
    store = Store(":memory:")
    r = analysed(store)
    first = r["games"]["invitation"]
    assert first["position"] == 1 and first["total"] == 3
    order = [first["game"]]
    current = first
    for _ in range(2):  # finish the game, then the next one from the same recording is offered
        store.update_game(current["game_id"], "one", status="done")
        nxt = games.choose_offer(store, "one", "s1", r["attempt_id"])
        current = games.invitation(nxt, store, "one")
        order.append(current["game"])
    assert len(set(order)) == 3 and current["position"] == 3
    store.update_game(current["game_id"], "one", status="skipped")
    assert games.choose_offer(store, "one", "s1", r["attempt_id"]) is None  # all three played


def test_a_new_recording_drops_every_game_from_earlier_recordings():
    store = Store(":memory:")
    analysed(store, patterns=(SVA, TENSE), thoughts=())
    out = analysed(store, text="My father works in a bank. I like tea", patterns=(), thoughts=())
    assert out["games"]["invitation"] is None  # her English was fine: nothing old comes back
    assert all(g["status"] in ("dropped", "done", "skipped") for g in store.games("one"))
    assert games.choose_offer(store, "one", "s2") is None  # not on the Meet screen either
    assert {p["action"] for p in out["games"]["plan"]} == {"dropped: from an earlier recording"}


def test_deleting_an_attempt_removes_its_games_and_rounds_never_touch_history():
    store = Store(":memory:")
    r = analysed(store)
    before = json.dumps(store.history("one"), sort_keys=True)
    gid = r["games"]["invitation"]["game_id"]
    store.update_game(gid, "one", rounds=[{"round": 0, "ok": True}], content={"rounds": []})
    assert json.dumps(store.history("one"), sort_keys=True) == before
    store.delete_attempt(r["attempt_id"], "one")
    assert store.games("one") == []
    analysed(store)
    assert store.delete_learner("one") == 1 and store.games("one") == []


def test_templates_work_for_every_game_without_the_llm():
    sources = {
        "family_group_chat": {"items": [{**SVA}]}, "time_post_office": {"items": [{**TENSE}]},
        "lost_and_found": {"items": [{**PREP}]},
        "movie_director": {"items": [{"concept_id": "wo", "category": "sentence_structure", "original": "I English learning am",
                                      "suggested": "I am learning English.", "explanation": "x"}]},
        "language_backpack": {"items": [{"hindi": "मुझे cooking पसंद है", "english": "I like cooking", "topic": "interests"}]},
        "thinking_cafe": {"with_fillers": "umm I am like studying", "clean": "I am studying", "fillers": ["umm", "like"],
                          "topic": "education"},
        "listening_camera": {"ideas": [{"topic": "name", "say": "My name is Priya"}, {"topic": "hometown", "say": "I live in Gujarat"}]},
    }
    for game, source in sources.items():
        c = asyncio.run(games.build_content(game, source, "beginner", TEXT, {}))
        assert c["rounds"] and c["source"] == "templates", game
        text = json.dumps(c, ensure_ascii=False).lower()
        assert not any(w in text for w in (" wrong", "mistake", " error", " bad ", "गलत")), game
        for r in c["rounds"]:
            assert r["target"] and r["hint_en"] and r["reason_en"] and r["reason_hi"], game
    lost = asyncio.run(games.build_content("lost_and_found", sources["lost_and_found"], "beginner", TEXT, {}))
    assert lost["rounds"][0]["scene"] == "map" and lost["rounds"][0]["little_word"] == "in"
    post = asyncio.run(games.build_content("time_post_office", sources["time_post_office"], "beginner", TEXT, {}))
    assert post["rounds"][0]["time"] == "past" and post["rounds"][0]["options"][0] == "went"
    director = asyncio.run(games.build_content("movie_director", sources["movie_director"], "beginner", TEXT, {}))
    assert director["rounds"][0]["roles"] == {"who": "I", "doing": "am learning", "what": "English"}


def test_llm_extras_are_guarded_and_failure_falls_back():
    source = {"items": [{"hindi": "मुझे cooking पसंद है", "english": "I like cooking", "topic": "interests"}]}
    good = FakeLLM({"expressions": ["I enjoy …"], "situations": [{"question": "What do you enjoy on Sundays?",
                                                                  "target": "I enjoy reading on Sundays."}]})
    c = asyncio.run(games.build_content("language_backpack", source, "beginner", TEXT, {"f": good}))
    assert c["rounds"][0]["expression"] == "I enjoy …" and c["rounds"][0]["situation"]["focus"] == "I enjoy"
    bad = FakeLLM({"expressions": ["मुझे पसंद है"], "situations": [{"question": "That was a mistake", "target": "x"}]})
    c = asyncio.run(games.build_content("language_backpack", source, "beginner", TEXT, {"f": bad}))
    assert c["rounds"][0]["expression"] == "I like cooking" and "situation" not in c["rounds"][0]
    assert {g["target"] for g in c["guard_log"]} == {"expression", "situation"}
    down = FakeLLM(RuntimeError("down"))
    c = asyncio.run(games.build_content("language_backpack", source, "beginner", TEXT, {"f": down}))
    assert c["source"] == "templates" and c["guard_log"][0]["action"] == "fallback to templates"
    chat = FakeLLM({"turns": [{"speaker": "Riya", "question": "And your parents?", "target": "My parents work in a bank.",
                               "other": "My parents works in a bank."}]})
    c = asyncio.run(games.build_content("family_group_chat", {"items": [SVA]}, "beginner", TEXT, {"f": chat}))
    assert c["rounds"][0]["more"][0]["speaker"] == "Riya (made-up)"


def test_father_work_does_not_pass_for_father_works():
    c = games.template("family_group_chat", {"items": [SVA]}, "beginner", TEXT)
    r = c["rounds"][0]
    assert r["focus"] == "father works"
    assert not games.check(r, "My father work in a bank")["ok"]
    assert games.check(r, "my father works in a bank")["ok"]
    assert not contains("My father work in a bank", "father works")


def test_not_caught_says_so():
    r = games.template("family_group_chat", {"items": [SVA]}, "beginner", TEXT)["rounds"][0]
    out = games.check(r, "")
    assert not out["caught"] and games.message(out, r)[0].startswith("I didn't catch that")


def test_filler_context_like_cooking_is_not_a_filler():
    text = "I like cooking and I am like very happy"
    r = run(text, {"events": [{"type": "filler", "quote": "I like"}, {"type": "filler", "quote": "am like"}]})
    m = r["mathematical_speech_analysis"]["metrics"]
    assert m["context_fillers"]["value"] == 1 and m["filled_pauses"]["value"] == 1
    assert m["context_fillers"]["working"] == "like"


def api(transcript="My father works in a bank", llm=None):
    """The first speech-to-text call is the recording; later ones are game rounds."""
    said = ["My father work in a bank"]

    class Reply:
        status_code, text = 200, ""

        def __init__(self, text):
            self.said = text

        def json(self):
            return {"transcript": self.said, "words": [], "audios": ["aGk="]}

    class Http:
        async def post(self, url, **kw):
            return Reply(said.pop(0) if said else transcript)

    store = Store(":memory:")
    app = create_app(env={"SARVAM_API_KEY": "k", "WHISPER_OFF": "1", "FILLER_PASS": "0"}, client=Http(), store=store,
                     llm={"f": llm or FakeLLM({"patterns": [SVA], "thoughts": []})})
    return TestClient(app), store


def test_game_api_ownership_content_check_and_demo():
    client, store = api()
    me = {"x-session-id": "s1", "x-learner-id": "l1"}
    rid = client.post("/reconcile", content=wav(), headers={**me, "content-type": "audio/wav"}).json()["recording_id"]
    out = client.post("/api/analyse", json={"recording_id": rid}, headers=me).json()
    invite = out["games"]["invitation"]
    assert invite["game"] == "family_group_chat"
    other = {"x-session-id": "s9", "x-learner-id": "l9"}
    assert client.post("/api/games", json={"game_id": invite["game_id"]}, headers=other).status_code == 404
    content = client.post("/api/games", json={"game_id": invite["game_id"]}, headers=me).json()
    assert content["rounds"][0]["target"] == "My father works in a bank"
    check = client.post(f"/api/games/check?game_id={invite['game_id']}&round=0", content=wav(),
                        headers={**me, "content-type": "audio/wav"}).json()
    assert check["ok"] and check["message"].startswith("Lovely")
    assert client.post(f"/api/games/check?game_id={invite['game_id']}&round=0", content=wav(),
                       headers={**other, "content-type": "audio/wav"}).status_code == 404
    assert client.post(f"/api/games/{invite['game_id']}/status", json={"status": "done"}, headers=me).status_code == 204
    kinds = [e["type"] for e in store.events("l1")]
    assert "game_completed" in kinds and "exercise_completed" not in kinds
    assert len(store.history("l1")) == 1
    # Typed demos get games too, under the demo learner.
    demo = client.post("/api/analyse", json={"demo_id": "beginner-1"}, headers=me).json()
    if demo["games"]["invitation"]:
        assert client.post("/api/games", json={"game_id": demo["games"]["invitation"]["game_id"]}, headers=me).status_code == 200


def test_game_check_with_the_older_form_says_kindly():
    client, _ = api(transcript="My father work in a bank")
    me = {"x-session-id": "s1", "x-learner-id": "l1"}
    rid = client.post("/reconcile", content=wav(), headers={**me, "content-type": "audio/wav"}).json()["recording_id"]
    gid = client.post("/api/analyse", json={"recording_id": rid}, headers=me).json()["games"]["invitation"]["game_id"]
    client.post("/api/games", json={"game_id": gid}, headers=me)
    check = client.post(f"/api/games/check?game_id={gid}&round=0", content=wav(), headers={**me, "content-type": "audio/wav"}).json()
    assert not check["ok"] and check["message"].startswith("Nice try")
    assert client.get("/api/games/next", headers={**me, "x-session-id": "s2"}).json()["invitation"]["game_id"] == gid


def test_verbatim_filler_evidence_never_changes_the_shown_counts():
    from backend.analysis.orchestrator import analyse
    from backend.app import text_transcription
    from .helpers import labels
    text = "I am from Jaipur and I like reading books with my friends"
    record = {"transcription": text_transcription(text, "r"), "wav": None,
              "verbatim": {"count": 4, "words": ["um", "uh", "um", "hmm"]}}
    out = asyncio.run(analyse(record, Store(":memory:"), "v", {"f": FakeLLM({"token_labels": labels(text)})}))
    m = out["mathematical_speech_analysis"]["metrics"]
    assert m["filler_evidence_verbatim"]["value"] == 4 and m["filled_pauses"]["value"] == 0
    assert out["transcription_metadata"]["transcript_used"] == text
    assert "thinking_cafe" in [g["game"] for g in out["games"]["all"]]  # used as evidence for the game


def test_open_cafe_round_is_judged_against_the_order_not_the_instruction():
    c = games.template("thinking_cafe", {"with_fillers": "umm I study", "clean": "I study science", "fillers": ["umm"],
                                         "topic": "name"}, "beginner", "")
    r = c["rounds"][1]
    assert games.open_question(r) == "What is your name?"
    asked = []

    class Judge(FakeLLM):
        async def complete(self, msgs):
            asked.append(json.loads(msgs[1]["content"])["question"])
            return '{"makes_sense": true}'

    assert asyncio.run(games.llm_open_check({"j": Judge({})}, games.open_question(r), "My name is Vibha.")) is True
    assert asked == ["What is your name?"]
    assert games.check(r, "My name is Vibha.")["ok"]  # the phrase check agrees when no model is available


def test_hesitation_sounds_are_fillers_not_hindi_and_do_not_open_the_backpack():
    from backend.text import describe
    assert describe("अं।")["filler"] and describe("आ।")["filler"] and describe("हम्म")["filler"]
    assert not describe("आ")["filler"]  # "आ रही" is a word, not a sound
    text = "I am from Jaipur. अं। आ। I study science. अं। I like music."
    r = run(text, {"thoughts": [{"topic": "other", "original": "अं। आ।", "meaning": "She adds more information after a pause.",
                                 "language": "hindi"}]})
    games_found = [g["game"] for g in r["games"]["all"]]
    assert "language_backpack" not in games_found and "thinking_cafe" in games_found
    assert r["mathematical_speech_analysis"]["metrics"]["hindi_ratio"]["value"] == 0
    assert any(g["target"] == "thought" and g["action"] == "dropped" for g in r["guard_log"])


def test_hear_it_slowly_asks_sarvam_for_a_slower_pace():
    sent = []

    class Reply:
        status_code, text = 200, ""

        def json(self):
            return {"transcript": "My father work in a bank", "words": [], "audios": ["aGk="]}

    class Http:
        async def post(self, url, **kw):
            if "text-to-speech" in url:
                sent.append(kw["json"]["pace"])
            return Reply()

    app = create_app(env={"SARVAM_API_KEY": "k", "WHISPER_OFF": "1", "FILLER_PASS": "0"}, client=Http(),
                     store=Store(":memory:"), llm={"f": FakeLLM({"patterns": [SVA]})})
    client = TestClient(app)
    me = {"x-session-id": "s1", "x-learner-id": "l1"}
    rid = client.post("/reconcile", content=wav(), headers={**me, "content-type": "audio/wav"}).json()["recording_id"]
    gid = client.post("/api/analyse", json={"recording_id": rid}, headers=me).json()["games"]["invitation"]["game_id"]
    client.post("/api/games", json={"game_id": gid}, headers=me)
    for speed in ("normal", "slow"):
        r = client.post("/api/tts", json={"game_id": gid, "round": 0, "part": "target", "speed": speed,
                                          "character_id": "didi", "tone": "gentle"}, headers=me)
        assert r.status_code == 200
    assert len(sent) == 2 and sent[1] < sent[0] * 0.7  # clearly slower, and not served from the normal cache


def test_post_office_second_letter_is_her_own_other_event_and_never_contradicts():
    transcript = "I Go to college yesterday. I को to shopping. Tomorrow."
    item = {"concept_id": "past", "category": "tense", "original": "I Go to college yesterday.",
            "suggested": "I went to college yesterday.", "explanation": "x"}
    own = FakeLLM({"time": "past", "second": {"question": "What will you do tomorrow?", "target": "I will go shopping tomorrow."}})
    c = asyncio.run(games.build_content("time_post_office", {"items": [item]}, "beginner", transcript, {"f": own}))
    second = c["rounds"][0]["second"]
    assert second["target"] == "I will go shopping tomorrow." and second["time"] == "future"
    assert second["question"] == "Your next letter goes to the Future mailbox. Say it for that time."  # code, not the LLM
    invented = FakeLLM({"time": "past", "second": {"question": "q", "target": "I will visit the zoo with my cousin tomorrow."}})
    c = asyncio.run(games.build_content("time_post_office", {"items": [item]}, "beginner", transcript, {"f": invented}))
    assert "second" not in c["rounds"][0] and c["guard_log"][0]["target"] == "second letter"
    same_time = FakeLLM({"time": "past", "second": {"question": "q", "target": "I went shopping yesterday."}})
    c = asyncio.run(games.build_content("time_post_office", {"items": [item]}, "beginner", transcript, {"f": same_time}))
    assert "second" not in c["rounds"][0]


def test_backpack_does_not_repeat_the_same_english():
    thoughts = [{"topic": "ambitions", "original": "मुझे इंग्लिश सीखनी है", "meaning": "I want to learn English.", "language": "hindi"},
                {"topic": "ambitions", "original": "इंग्लिश सीखना चाहती हूँ", "meaning": "I want to learn English.", "language": "hindi"}]
    found, _ = games.find({"pauses": []}, [], [], [], [], thoughts, None, None, games.config("games"), False)
    assert len(found["language_backpack"]["source"]["items"]) == 1


def test_a_blank_suggestion_becomes_finish_the_scene_and_any_good_ending_passes():
    pattern = {"id": "aux_am", "category": "sentence_structure", "count": 1, "status": "unresolved", "uncertainty": False,
               "occurrences": [{"original": "I like to.", "suggested": "I like to [do something].", "explanation": "x"}]}
    found, _ = games.find({"pauses": []}, [], [], [], [pattern], [], None, None, games.config("games"), False)
    item = found["movie_director"]["source"]["items"][0]
    assert item["suggested"] is None and item["original"] == "I like to"
    r = games.template("movie_director", found["movie_director"]["source"], "beginner", "I like to.")["rounds"][0]
    assert r["kind"] == "finish" and r["check"] == "open" and "[" not in json.dumps(r)
    assert games.check(r, "I like to dance.")["ok"]
    assert not games.check(r, "I like to")["ok"]  # the scene still needs an ending
    sva = {**pattern, "category": "subject_verb_agreement"}
    found, _ = games.find({"pauses": []}, [], [], [], [sva], [], None, None, games.config("games"), False)
    assert "family_group_chat" not in found and "movie_director" in found


def test_a_blank_is_never_the_try_this_fix():
    r = run("I like to.", {"one_fix": {"original": "I like to.", "suggested": "I like to [do something].", "why": "x"}})
    assert r["feedback"]["try_this"] is None
    assert any(g["target"] == "one_fix" and "blank" in g["reason"] for g in r["guard_log"])


def test_pause_architect_is_removed_and_old_rows_are_never_offered():
    assert "pause_architect" not in games.GAMES and "pause_architect" not in games.config("games")["games"]
    tokens = toks("I am studying computer science. I live in Gujarat.")
    math = {"pauses": [{"previous_i": 2, "duration": 4.0, "placement": "within_sentence"}]}
    found, _ = games.find(math, tokens, [{"start": 0, "end": 4}, {"start": 5, "end": 8}], [], [], [], None, None,
                          games.config("games"), True)
    assert "pause_architect" not in found
    store = Store(":memory:")
    store.add_game("old", "one", "a1", "pause_architect", 9, "beginner", {"source": {}})
    assert games.choose_offer(store, "one", "s1", "a1") is None


def test_a_missing_small_word_from_the_thought_map_opens_lost_and_found():
    text = "My name is Ananya. I Live Jaipur. I live. Home. I learn. English. I"
    r = run(text, {"thoughts": [{"topic": "name", "original": "My name is Ananya.", "meaning": "My name is Ananya.", "language": "english"},
                                {"topic": "hometown", "original": "I Live Jaipur.", "meaning": "I live in Jaipur.", "language": "mixed"},
                                {"topic": "skills", "original": "I learn. English.", "meaning": "I am learning English.", "language": "mixed"}]})
    lost = next(g for g in r["games"]["all"] if g["game"] == "lost_and_found")
    item = lost["source"]["items"][0]
    assert (item["original"], item["suggested"]) == ("I Live Jaipur", "I live in Jaipur")
    c = games.template("lost_and_found", lost["source"], "beginner", text)
    assert c["rounds"][0]["little_word"] == "in" and c["rounds"][0]["scene"] == "map"
    assert games.check(c["rounds"][0], "I live in Jaipur")["ok"] and not games.check(c["rounds"][0], "I live Jaipur")["ok"]
    # "I learn. English." -> "I am learning English." changes more than a small word: not this game.
    assert len(lost["source"]["items"]) == 1
