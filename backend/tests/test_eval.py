import asyncio

from eval.llm_eval import prf, run, weighted
from backend.settings import config

from .helpers import FakeLLM, labels


def test_metrics_and_weighting_with_a_stand_in():
    text = "I am live in Jaipur और मुझे पढ़ना पसंद है"
    reply = {"token_labels": labels(text), "patterns": [{"category": "tense", "concept_id": "a", "original": "am live",
             "suggested": "live", "explanation": "x"}]}
    rows = asyncio.run(run([{"id": 1, "transcript": text, "grammar": ["I am live"], "boundaries": [5]}],
                           {"f": FakeLLM(reply)}, config("thresholds")))
    assert rows["f"]["grammar_f1"] == 1 and rows["f"]["boundary_f1"] == 1 and rows["f"]["false_correction_rate"] == 0
    score = weighted(rows, config("llm_eval_weights"))["f"]
    assert "translation" in score["not_measured"] and 0 <= score["score"] <= 1
    assert prf(set(), set())[2] is None
