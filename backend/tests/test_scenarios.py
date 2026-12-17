from .helpers import run

SPEECH = [(0.5, 3.0), (3.2, 6.0)]


def signals(result):
    return {o["signal"] for o in result["behavioural_observations"]["observations"]}


def fix(original, suggested):
    return {"original": original, "suggested": suggested, "why": "A small step."}


def value(result, name):
    return result["mathematical_speech_analysis"]["metrics"][name]["value"]


def test_mostly_english():
    r = run("I am from Jaipur and I like reading books", speech=SPEECH, duration=6.5)
    assert value(r, "english_ratio") > 80 and not r["module_errors"]


def test_frequent_hindi_switching():
    r = run("I like मुझे cricket खेलना very बहुत much", speech=SPEECH, duration=6.5)
    assert value(r, "switches") >= 5
    assert r["hindi_english_analysis"]["metrics"]["hindi_verbs"]["items"] == ["खेलना"]


def test_all_hindi_and_all_english():
    hindi = run("मेरा नाम प्रिया है मैं पढ़ती हूँ", speech=SPEECH, duration=6.5)
    assert value(hindi, "hindi_ratio") == 100 and value(hindi, "switches") == 0
    assert hindi["english_grammar_analysis"]["patterns"] == []
    english = run("my name is Priya and I study", speech=SPEECH, duration=6.5)
    assert value(english, "hindi_ratio") == 0


def test_imperfect_but_fluent_and_successful_despite_errors():
    r = run("I am live in Jaipur and she do not likes tea", {
        "patterns": [{"category": "subject_verb_agreement", "concept_id": "do_does", "original": "she do not likes",
                      "suggested": "she does not like", "explanation": "Use does with she."}],
        "communication_success": {"value": "yes", "evidence": "I am live in Jaipur"}}, speech=SPEECH, duration=6.5)
    assert r["semantic_analysis"]["communication_success"]["value"] == "yes"
    assert r["english_grammar_analysis"]["patterns"][0]["id"] == "do_does"


def test_repeated_concept_is_one_pattern():
    r = run("I am live in Jaipur and I am work in a shop", {"patterns": [
        {"category": "tense", "concept_id": "aux_am", "original": "I am live", "suggested": "I live", "explanation": "x"},
        {"category": "tense", "concept_id": "aux_am", "original": "I am work", "suggested": "I work", "explanation": "x"}]})
    patterns = r["english_grammar_analysis"]["patterns"]
    assert len(patterns) == 1 and patterns[0]["count"] == 2


def test_accurate_but_slow():
    r = run("I am from Jaipur", speech=[(0.2, 3.0), (6, 12)], duration=13.0)
    assert "very_slow_speech" in signals(r) and "long_pause" in signals(r)


def test_long_initial_silence():
    assert "long_initial_silence" in signals(run("hello there friend", speech=[(6, 8)], duration=9.0))


def test_self_correcting():
    r = run("I goed no I went to market", {
        "events": [{"type": "self_correction", "quote": "I went", "resolved": True}],
        "patterns": [{"category": "tense", "concept_id": "past_go", "original": "I goed", "suggested": "I went", "explanation": "x"}]})
    assert "self_correction" in signals(r)
    assert r["english_grammar_analysis"]["patterns"][0]["status"] == "self_corrected"


def test_repeated_restarts():
    r = run("I I want want to to go", {"events": [{"type": "false_start", "quote": "I want"}] * 3})
    assert "frequent_restarts" in signals(r)
    assert len(r["mathematical_speech_analysis"]["metrics"]["false_starts"]["immediate_restarts"]) == 3


def test_explicit_requests_and_apologies():
    r = run("sorry sorry my English please help me give harder exercise मुझे English नहीं आती", {"events": [
        {"type": "apology", "quote": "sorry"}, {"type": "apology", "quote": "sorry my"},
        {"type": "help_request", "quote": "please help me"}, {"type": "harder_exercise_request", "quote": "harder exercise"}]})
    assert {"repeated_apologies", "asked_for_help", "asked_for_harder", "explicit_not_know_english"} <= signals(r)


def test_without_statements_nothing_is_claimed():
    r = run("I am fine", speech=SPEECH, duration=6.5)
    assert "asked_for_help" in r["behavioural_observations"]["not_observed_or_unavailable"]


def test_events_without_a_matching_quote_are_ignored():
    r = run("I am fine", {"events": [{"type": "help_request", "quote": "help me please"}]})
    assert "asked_for_help" not in signals(r)


def test_indices_and_recommendation():
    r = run("I am live in Jaipur and मुझे पढ़ना पसंद है", {"patterns": [
        {"category": "tense", "concept_id": "aux_am", "original": "I am live", "suggested": "I live", "explanation": "Drop am."}]},
        speech=SPEECH, duration=6.5)
    index = r["learner_support_indices"]["grammar_support"]
    assert 0 <= index["value"] <= 1 and index["coverage"] == 1
    assert r["recommended_learning_opportunity"]["concept_id"] == "aux_am"
    assert not any(word in str(r["support_profile"]).lower() for word in ("'nervous'", "'confident'"))


def test_very_short_and_empty():
    short = run("hi")
    assert short["learner_support_indices"]["grammar_support"]["value"] is None
    empty = run("")
    assert empty["feedback"]["source"] == "none" and not empty["module_errors"]
