"""One test for each remaining P0/P1 parameter."""
from .helpers import run

SPEECH = [(0.0, 2.0), (3.0, 6.0)]


def test_hindi_nouns_verbs_substitutions_and_switch_after_pause():
    text = "I like my shop and खाना बनाना"
    tags = [("english", "other")] * 3 + [("hindi", "noun"), ("english", "other"), ("hindi", "noun"), ("hindi", "verb")]
    r = run(text, {"token_labels": [{"i": i, "lang": l, "pos": p} for i, (l, p) in enumerate(tags)]})
    m = r["hindi_english_analysis"]["metrics"]
    assert m["hindi_nouns"]["value"] == 2 and m["hindi_verbs"]["value"] == 1
    assert m["hindi_noun_substitutions"]["value"] == 2 and m["hindi_verb_substitutions"]["value"] == 1
    from backend.analysis import speech_math
    from backend.analysis.hinglish import analyse
    from backend.settings import config
    from .test_math import toks
    words = toks(("I", "english", 0, 1), ("खाना", "hindi", 2, 3))
    pauses = speech_math.pause_list([(0, 1), (2, 3)], 3, 0.5, words, [])
    after = analyse(words, [], pauses, True, True, config("thresholds"))["metrics"]["switches_after_pause"]
    assert after["value"] == 1


def test_vocabulary_counts_and_ttr():
    v = run("I like books and I like music")["english_grammar_analysis"]["vocabulary"]
    assert v["total_lexical"]["value"] == 4 and v["unique_lexical"]["value"] == 3
    assert v["ttr"]["value"] == 0.75 and v["english_ttr"]["value"] is None
    assert v["repeated_lexical"] == {"like": 2}


def test_every_grammar_category_is_reported():
    names = ["articles", "subject_verb_agreement", "tense", "prepositions", "sentence_structure",
             "incomplete_sentence", "word_choice", "hindi_influence"]
    words = [f"word{i}" for i in range(len(names))]
    r = run(" ".join(words), {"patterns": [{"category": c, "concept_id": c, "original": w, "suggested": w + "s",
                                            "explanation": "x"} for c, w in zip(names, words)]})
    assert all(r["english_grammar_analysis"]["categories"][c]["value"] == 1 for c in names)


def test_natural_fragment_is_not_an_incomplete_sentence():
    r = run("From Jaipur", {"sentences": [{"start": 0, "end": 1, "kind": "natural_fragment", "language": "english"}],
                            "patterns": [{"category": "incomplete_sentence", "concept_id": "f", "original": "From Jaipur",
                                          "suggested": "I am from Jaipur", "explanation": "x"}]})
    assert r["english_grammar_analysis"]["patterns"] == []


def test_hindi_repeats_completion_and_switch_counts():
    text = "I like मेरा shop मेरा shop because"
    r = run(text, {"token_labels": [{"i": i, "lang": "hindi" if w == "मेरा" else "english"} for i, w in enumerate(text.split())],
                   "sentences": [{"start": 0, "end": 6, "kind": "abandoned", "language": "english"}]})
    m = r["hindi_english_analysis"]["metrics"]
    assert m["repeated_hindi_phrases"]["items"] == {"meraa": 2} and m["completed_english_thoughts"]["value"] == 0
    assert m["english_to_hindi"]["value"] == 2 and m["intra_sentence_switches"]["value"] == 4
    again = run("मुझे पसंद है and मुझे पसंद है")["hindi_english_analysis"]["metrics"]
    assert "mujhe pasand" in again["repeated_hindi_phrases"]["items"]


def test_thought_map_keeps_only_what_was_said():
    r = run("I am from Jaipur", {"thoughts": [
        {"topic": "hometown", "original": "from Jaipur", "meaning": "She is from Jaipur"},
        {"topic": "family", "original": "my father", "meaning": "invented"}]})
    assert [t["topic"] for t in r["thought_map"]] == ["hometown"]
    assert r["semantic_analysis"]["topic_coverage"]["value"] == ["hometown"]


def test_semantic_judgements_carry_evidence():
    judged = {k: {"value": "yes", "evidence": "I am from Jaipur"} for k in
              ("intent", "relevance", "clarity", "communication_success", "coherence", "organisation")}
    r = run("I am from Jaipur", judged)
    assert all(r["semantic_analysis"][k]["evidence"] for k in judged)


def test_sudden_switch_and_abandoned_sentence():
    r = run("I want to मुझे पढ़ना पसंद", {"events": [{"type": "abandoned_sentence", "quote": "I want to"}]})
    found = {o["signal"] for o in r["behavioural_observations"]["observations"]}
    assert {"sudden_switch_to_hindi", "abandoned_sentence"} <= found


def test_pause_placement_and_continuity():
    from backend.analysis import speech_math
    from backend.settings import config
    from .test_math import toks
    words = toks(("I", "english", 0, 1), ("go", "english", 1, 2), ("home", "english", 3, 4))
    r = speech_math.analyse(words, [(0, 2), (3, 4)], 4.0, [{"start": 0, "end": 2}], [], 0, config("thresholds"))
    assert r["pauses"][0]["placement"] == "within_sentence"
    assert r["metrics"]["speech_continuity"]["mean_s"] == 1.5


def test_applied_concepts_feed_the_practice_index():
    from backend.storage import Store
    store = Store(":memory:")
    store.save_attempt("old", "one", "tell-me-about-yourself", {"patterns": [{"id": "aux_am"}]})
    r = run("I live in Jaipur with my family", {"concept_checks": [
        {"concept_id": "aux_am", "had_opportunity": True, "used_correctly": True}]}, store=store)
    assert r["feature_vector"]["applied_concepts"]["raw"] == 1
