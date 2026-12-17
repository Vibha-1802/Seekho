"""Progress comparison, encouragement claims, practice and voice segments."""
import re

from backend.analysis import compare, segments
from backend.analysis.guard import unsafe, unsafe_hindi
from backend.storage import Store

from .helpers import run

FIRST = "मैं जयपुर से हूँ। I like books"
SECOND = "I am from Jaipur. I like books"
THOUGHT_THEN = {"topic": "hometown", "original": "मैं जयपुर से हूँ", "meaning": "I am from Jaipur", "language": "hindi"}
THOUGHT_NOW = {"topic": "hometown", "original": "I am from Jaipur", "meaning": "I am from Jaipur", "language": "english"}
SPEECH = [(0.5, 4.0), (4.6, 8.0)]


def two(first_llm, second_llm, first=FIRST, second=SECOND, speech=SPEECH, store=None):
    store = store or Store(":memory:")
    a = run(first, first_llm, speech=speech, duration=9.0, store=store)
    b = run(second, second_llm, speech=speech, duration=9.0, store=store)
    return a, b, store


def all_text(result):
    p = result["progress_comparison"]
    return [c["text"] for c in p.get("wins", []) + p.get("effort", [])]


def test_first_attempt_is_a_baseline_only():
    r = run(FIRST, {"thoughts": [THOUGHT_THEN]}, speech=SPEECH, duration=9.0)
    p = r["progress_comparison"]
    assert p["baseline"] and p["records"] == [] and p["wins"] == [] and p["then_vs_now"] is None
    assert "first try" in r["feedback"]["progress"]["message"]


def test_hindi_thought_now_in_english_is_a_win():
    _, b, store = two({"thoughts": [THOUGHT_THEN]},
                      {"thoughts": [THOUGHT_NOW], "rethought": [{"previous_id": 0, "current_id": 0, "meaning_kept": True}]})
    win = b["progress_comparison"]["wins"][0]
    assert win["type"] == "hindi_to_english" and "I am from Jaipur" in win["text"]
    assert any(s["lang"] == "en" and s["role"] == "target" and s["text"] == "I am from Jaipur" for s in win["hi"])
    saved = store.comparisons("one", b["attempt_id"])
    assert saved and saved[0]["other"] != b["attempt_id"] and saved[0]["kind"] == "previous"


def test_changed_facts_are_not_a_win():
    _, b, _ = two({"thoughts": [THOUGHT_THEN]},
                  {"thoughts": [{**THOUGHT_NOW, "original": "I am from Delhi"}],
                   "rethought": [{"previous_id": 0, "current_id": 0, "meaning_kept": False, "information_changed": True}]},
                  second="I am from Delhi. I like books")
    assert not [w for w in b["progress_comparison"]["wins"] if w["type"] == "hindi_to_english"]


def test_absent_pattern_without_opportunity_is_not_learned():
    pattern = {"category": "tense", "concept_id": "aux_am", "original": "I am live", "suggested": "I live", "explanation": "x"}
    _, b, _ = two({"patterns": [pattern]}, {}, first="I am live in Jaipur", second="My name is Asha")
    g = b["progress_comparison"]["records"][0]["grammar"]
    assert g["corrected"] == [] and g["no_comparable_opportunity"] == ["aux_am"]
    assert not any(w["type"] in ("grammar_corrected", "fix_applied") for w in b["progress_comparison"]["wins"])


def test_fix_used_next_time_is_a_win():
    pattern = {"category": "tense", "concept_id": "aux_am", "original": "I am live", "suggested": "I live", "explanation": "x"}
    fix = {"original": "I am live", "suggested": "I live", "why": "x"}
    _, b, _ = two({"patterns": [pattern], "one_fix": fix}, {}, first="I am live in Jaipur", second="I live in Jaipur")
    assert b["progress_comparison"]["wins"][0]["type"] == "fix_applied"


def test_more_english_and_more_errors_says_bigger_sentences_kindly():
    p1 = {"category": "articles", "concept_id": "art", "original": "a books", "suggested": "books", "explanation": "x"}
    p2 = {"category": "tense", "concept_id": "aux", "original": "I going", "suggested": "I go", "explanation": "x"}
    _, b, _ = two({"patterns": [p1]}, {"patterns": [p1, p2]}, first="I like a books",
                  second="I like a books and I going to college every day with my friends")
    p = b["progress_comparison"]
    assert p["bigger_sentences"]
    text = " ".join(s["text"] for s in b["feedback"]["segments"]["en"]["progress"])
    assert "bigger sentences" in text and "worse" not in text.lower()


def test_no_improvement_gives_only_real_effort():
    _, b, _ = two({}, {}, first="I like books", second="I like books")
    p = b["progress_comparison"]
    assert p["wins"] == [] and p["effort"][0]["text"] == "You tried again."
    assert any("seconds" in e["text"] for e in p["effort"])


def test_missing_metric_is_skipped_not_zero():
    store = Store(":memory:")
    run(FIRST, {}, store=store)  # typed: no audio
    b = run(SECOND, {}, speech=SPEECH, duration=9.0, store=store)
    rate = b["progress_comparison"]["records"][0]["metrics"]["speaking_rate"]
    assert rate["status"] == "skipped" and "delta" not in rate and rate["then"] is None


def test_every_claim_maps_to_data():
    _, b, _ = two({"thoughts": [THOUGHT_THEN]},
                  {"thoughts": [THOUGHT_NOW], "rethought": [{"previous_id": 0, "current_id": 0, "meaning_kept": True}]})
    p = b["progress_comparison"]
    for claim in p["wins"] + p["effort"] + p["candidates"]:
        assert claim["data"]["field"]
    shown = [s["text"] for s in b["feedback"]["segments"]["en"]["progress"]]
    assert all(any(c["text"] == t for c in p["wins"] + p["effort"]) or "bigger" in t for t in shown)


def test_first_and_previous_both_compared_from_the_third_attempt():
    store = Store(":memory:")
    for text in (FIRST, "I like books", SECOND):
        r = run(text, {}, speech=SPEECH, duration=9.0, store=store)
    kinds = sorted(c["kind"] for c in store.comparisons("one", r["attempt_id"]))
    assert kinds == ["first", "previous"]
    assert r["progress_comparison"]["then_vs_now"]["then"]["reconciled_transcript"] == FIRST


def test_hindi_mode_targets_are_english_and_explanations_hindi():
    fix = {"original": "I am live", "suggested": "I live", "why": "Just say live."}
    pattern = {"category": "tense", "concept_id": "aux_am", "original": "I am live", "suggested": "I live", "explanation": "x"}
    r = run("I am live in Jaipur", {"patterns": [pattern], "one_fix": fix, "upgraded_answer": "I live in Jaipur.",
                                    "hindi": {"why": "‘am’ की ज़रूरत नहीं है।"}})
    hi = r["feedback"]["segments"]["hi"]
    assert hi["try_this"][0]["lang"] == "hi" and hi["try_this"][1] == {"text": "I live", "lang": "en", "role": "target"}
    assert any(s["lang"] == "en" and s["role"] == "target" for s in hi["upgraded"])
    assert not [g for g in r["guard_log"] if g["target"] == "segments"]


def test_banned_words_in_english_and_hindi():
    assert unsafe_hindi("यह गलत है") and unsafe_hindi("आपकी ग़लती") and unsafe_hindi("बुरा") and unsafe_hindi("असफल")
    assert unsafe("That was a mistake") and not unsafe_hindi("बहुत अच्छा")
    r = run("I like books", {"hindi": {"strength": "यह गलत था", "next_step": "फिर से बोलें"}})
    assert r["feedback"]["segments"]["hi"]["strength"][0]["text"] == segments.DEFAULT_HI["strength"]
    every = [s["text"] for lang in r["feedback"]["segments"].values() for items in lang.values() for s in items]
    assert not any(unsafe_hindi(t) for t in every)


def test_delete_removes_metrics_and_comparisons():
    _, b, store = two({}, {})
    first = store.history("one")[0]["id"]
    assert store.delete_attempt(first, "one")
    assert store.comparisons("one") == []
    assert store.delete_learner("one") == 1 and store.history("one") == []


def test_practice_another_word_for_a_word_used_in_separate_sentences():
    text = "I like books. I like music. I like cricket. I like Jaipur. My name is Asha and I live here."
    r = run(text, {"upgraded_answer": "I like books, music and cricket.",
                   "practice": {"alternatives": [{"word": "like", "options": ["enjoy", "love"]}]}})
    card = r["feedback"]["practice"]
    assert card["kind"] == "repetition" and card["items"][0]["options"] == ["like", "enjoy", "love"]
    assert card["items"][0]["sentence"] == "I like books, music and cricket."  # from the upgraded answer, no gap
    assert "'like' × 4" in r["practice_selection"]["detected"]["repetition"]
    spoken = [s["text"] for s in r["feedback"]["segments"]["en"]["practice"] if s["role"] == "target"]
    assert spoken == ["I enjoy books, music and cricket."]


def test_a_word_said_twice_in_a_row_is_said_once_not_swapped():
    text = "uh I like like dancing and my name is Asha and I am from Jaipur and I live with my family"
    r = run(text, {"upgraded_answer": "My name is Asha. I am from Jaipur. I like dancing. I live with my family."})
    card = r["feedback"]["practice"]
    assert card["kind"] == "stumbles" and card["items"] == [{"say": "I like dancing."}]
    assert "repetition" not in r["practice_selection"]["detected"]  # one stumble is not overuse
    no_upgrade = run(text, {})
    assert no_upgrade["feedback"]["practice"]["items"][0]["say"].startswith("I like dancing")


def test_practice_idea_prompts_for_long_pauses():
    words = " ".join(["I", "am", "from", "Jaipur", "and", "I", "study", "science", "at", "college", "with", "my",
                      "friends", "every", "day", "now"])
    r = run(words, {"thoughts": [{"topic": "hometown", "original": "I am from Jaipur", "meaning": "x", "language": "english"}]},
            speech=[(0.2, 3.0), (5.5, 9.0), (11.5, 20.0)], duration=21.0)
    card = r["feedback"]["practice"]
    assert card["kind"] == "pauses" and "2 pauses" in card["evidence"]
    assert all("___" in i["say"] for i in card["items"])
    assert not any("I am from" in i["say"] for i in card["items"])  # hometown was covered


def test_practice_examples_for_sentence_building():
    r = run("I want to college I go my father he", {
        "sentences": [{"start": 0, "end": 3, "kind": "abandoned", "language": "english"},
                      {"start": 4, "end": 6, "kind": "abandoned", "language": "english"},
                      {"start": 7, "end": 8, "kind": "complete", "language": "english"}],
        "upgraded_answer": "I want to go to college. My father helps me."})
    card = r["feedback"]["practice"]
    assert card["kind"] in ("say_more", "sentence_building")
    r2 = run(" ".join(["I want to college I go my father he"] * 3), {
        "sentences": [{"start": 0, "end": 7, "kind": "abandoned", "language": "english"},
                      {"start": 8, "end": 15, "kind": "abandoned", "language": "english"},
                      {"start": 16, "end": 23, "kind": "complete", "language": "english"}],
        "upgraded_answer": "I want to go to college. My father helps me."})
    assert r2["feedback"]["practice"]["kind"] == "sentence_building"
    assert r2["feedback"]["practice"]["items"][0]["say"] == "I want to go to college."
