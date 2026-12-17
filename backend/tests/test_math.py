import pytest

from backend.analysis import speech_math
from backend.analysis.patterns import recognise, smooth, support_index
from backend.analysis.tokens import _token
from backend.settings import config


def toks(*words):
    """(word, lang, start_s, end_s)"""
    out = []
    for i, (word, lang, start, end) in enumerate(words):
        t = _token(word, None if start is None else int(start * 1000), None if end is None else int(end * 1000))
        t.update(i=i, lang=lang)
        out.append(t)
    return out


WORDS = [("I", "english", 1.0, 1.2), ("like", "english", 1.2, 1.5), ("uh", "filler", 1.5, 1.8),
         ("पढ़ना", "hindi", 3.0, 3.5), ("a", "english", 3.5, 3.7), ("lot", "english", 6.0, 6.4)]
SPEECH = [(1.0, 1.8), (3.0, 3.7), (6.0, 6.4)]


def value(result, name):
    return result["metrics"][name]["value"]


def test_every_formula():
    r = speech_math.analyse(toks(*WORDS), SPEECH, 10.0, [], [], 0, config("thresholds"))
    n, t, s = 5, 10.0, 1.9
    assert value(r, "speaking_rate") == pytest.approx(60 * n / t)
    assert value(r, "articulation_rate") == pytest.approx(60 * n / s, abs=1e-3)
    assert value(r, "speech_duration") + value(r, "non_speech_duration") == pytest.approx(t)
    assert value(r, "speech_occupancy") == pytest.approx(19.0)
    assert value(r, "non_speech_percentage") == pytest.approx(81.0)
    assert value(r, "speech_to_silence") == pytest.approx(s / (t - s), abs=1e-3)
    assert value(r, "silent_pauses") == 2
    assert value(r, "pause_frequency") == pytest.approx(12.0)
    assert value(r, "pause_mean") == pytest.approx(1.75)
    assert value(r, "pause_max") == pytest.approx(2.3)
    assert value(r, "pause_std") == pytest.approx(0.55)
    assert value(r, "filler_frequency") == pytest.approx(6.0)
    assert value(r, "english_ratio") == pytest.approx(80)
    assert value(r, "hindi_ratio") == pytest.approx(20)
    assert value(r, "unclassified_ratio") == 0
    assert value(r, "switching_frequency") == pytest.approx(12.0)
    assert value(r, "response_latency") == 1.0
    assert value(r, "leading_silence") == 1.0
    assert value(r, "trailing_silence") == pytest.approx(3.6)
    assert r["metrics"]["speech_continuity"]["distribution_s"] == [0.8, 0.7, 0.4]
    assert [p["switch_after"] for p in r["pauses"]] == [True, False]


def test_short_gaps_are_not_pauses_and_punctuation_never_counts():
    r = speech_math.analyse(toks(("Yes.", "english", 0, 1), ("No.", "english", 1.2, 2)), [(0, 1), (1.2, 2)], 2.0, [], [], 0, config("thresholds"))
    assert value(r, "silent_pauses") == 0
    assert value(r, "pause_mean") is None and r["metrics"]["pause_mean"]["status"] == "unavailable"


def test_zero_denominators_are_null_not_zero():
    r = speech_math.analyse([], [], 3.0, [], [], 0, config("thresholds"))
    for name in ("speaking_rate", "articulation_rate", "english_ratio", "response_latency", "switching_frequency"):
        assert value(r, name) is None, name


def test_no_audio_and_no_labels():
    words = toks(("I", "unknown", None, None), ("am", "unknown", None, None))
    r = speech_math.analyse(words, None, None, [], [], 1, config("thresholds"))
    assert value(r, "speaking_rate") is None and value(r, "english_ratio") is None
    assert r["metrics"]["filled_pauses"]["uncertain"] == 1


def test_proper_and_ambiguous_words_do_not_create_switches():
    words = toks(("I", "english", None, None), ("Priya", "proper", None, None), ("main", "ambiguous", None, None), ("am", "english", None, None))
    assert speech_math.language_runs(words) == []


def test_restarts():
    words = toks(*[(w, "english", None, None) for w in "I I want to want to go".split()])
    assert speech_math.immediate_restarts(words) == ["I", "want to"]


def test_bayes_four_of_five():
    out = smooth(4, 5)
    assert out["raw"] == 0.8 and round(out["mean"], 4) == 0.7143
    low, high = out["credible_interval_95"]
    assert 0 < low < out["mean"] < high < 1


def test_bayes_without_observations_shows_only_the_prior():
    out = smooth(0, 0)
    assert out["mean"] is None and out["prior"]["mean"] == 0.5


def test_index_renormalises_over_available_features():
    feats = {"a": {"raw": 1, "normalised": 1.0, "evidence": []}, "b": {"raw": 0, "normalised": 0.0, "evidence": []},
             "c": {"raw": None, "normalised": None, "evidence": []}}
    out = support_index("x", {"a": 0.4, "b": 0.2, "c": 0.4}, feats, 0.5, True)
    assert out["value"] == pytest.approx(2 / 3) and out["coverage"] == 0.6 and out["missing_features"] == ["c"]
    assert support_index("x", {"a": 0.2, "c": 0.8}, feats, 0.5, True)["value"] is None
    assert support_index("x", {"a": 1.0}, feats, 0.5, False)["value"] is None


def test_words_without_detected_speech_are_unavailable_not_zero():
    r = speech_math.analyse(toks(("hello", "english", 0, 1)), [], 3.0, [], [], 0, config("thresholds"))
    assert value(r, "speaking_rate") is None and value(r, "speech_duration") is None
    assert value(r, "total_duration") == 3.0


def test_worked_examples_use_the_real_numbers():
    from backend.analysis.common import ratio
    from backend.analysis.patterns import smooth
    assert ratio(42, 30, "words/min", "60*N/T", "x", 60)["working"] == "60 × 42 ÷ 30 = 84"
    assert ratio(1, 0, "%", "x", "x")["value"] is None
    assert smooth(4, 5)["working"].endswith("= 5 ÷ 7 = 0.714")
