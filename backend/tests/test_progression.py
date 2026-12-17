from backend.analysis import progression

from .helpers import run
from backend.storage import Store


def attempt(i, created=0, exercise="intro", **extra):
    return {"id": f"a{i}", "created": created, "exercise": exercise, **extra}


FIRST = attempt(0, patterns=[{"id": "aux_am"}, {"id": "past"}], introduced_words=["graduated"],
                thoughts=[{"original": "मैं पढ़ती हूँ", "meaning": "I study", "language": "hindi"}])


def check(concept, opportunity=True, right=True):
    return {"concept_id": concept, "had_opportunity": opportunity, "used_correctly": right}


def compute(current, events=(), history=(FIRST,), similarity=lambda a, b: 0.9):
    return progression.compute(list(history), current, list(events), 0.8, similarity)


def event(kind, attempt_id="a1", **data):
    return {"type": kind, "attempt": attempt_id, "data": data}


def test_first_attempt_is_insufficient_history_not_zero():
    out = progression.compute([], attempt(1), [], 0.8)
    assert all(out[m]["value"] is None and out[m]["reason"] == "insufficient history" for m in progression.MEASURES)


def test_improvement_no_improvement_and_no_opportunity():
    better = compute(attempt(1, concept_checks=[check("aux_am"), check("past", right=False)]))
    assert better["grammar_improvement"]["value"] == 0.5
    assert better["repeated_learning_gaps"]["concepts"]["past"]["unresolved"] == 1
    assert better["repeated_learning_gaps"]["concepts"]["aux_am"]["independent"] == 1
    none = compute(attempt(1, concept_checks=[check("aux_am", right=False)]))
    assert none["grammar_improvement"]["value"] == 0
    absent = compute(attempt(1, concept_checks=[check("aux_am", opportunity=False)]))
    assert absent["grammar_improvement"]["value"] is None


def test_vocabulary_immediate_delayed_prompted_independent():
    checks = [{"word": "graduated", "had_opportunity": True, "reused": True}]
    soon = compute(attempt(1, created=60, word_checks=checks))["vocabulary_retention"]
    assert soon["value"] == 1 and soon["kinds"] == {"immediate": 1, "delayed": 0, "prompted": 0, "independent": 1}
    later = compute(attempt(1, created=2 * 86400, word_checks=checks), [event("hint_delivered")])["vocabulary_retention"]
    assert later["kinds"]["delayed"] == 1 and later["kinds"]["prompted"] == 1


def test_transfer_success_failure_and_no_new_context():
    good = compute(attempt(1, exercise="shop", concept_checks=[check("aux_am")]))
    assert good["knowledge_transfer"]["value"] == 1
    bad = compute(attempt(1, exercise="shop", concept_checks=[check("aux_am", right=False)]))
    assert bad["knowledge_transfer"]["value"] == 0
    assert compute(attempt(1, concept_checks=[check("aux_am")]))["knowledge_transfer"]["value"] is None


def test_meaning_preservation_and_changed_information():
    now = attempt(1, thoughts=[{"meaning": "I study", "language": "english"}],
                  rethought=[{"previous_id": 0, "current_id": 0, "meaning_kept": True, "information_changed": False}])
    out = compute(now)
    assert out["meaning_preservation"]["value"] == 1 and out["hindi_to_english_progression"]["value"] == 1
    assert compute(now, similarity=lambda a, b: 0.3)["meaning_preservation"]["value"] == 0
    assert compute(now, similarity=lambda a, b: None)["meaning_preservation"]["value"] is None
    now["rethought"][0]["information_changed"] = True
    assert compute(now)["meaning_preservation"]["value"] is None


def test_hint_dependency_falls():
    done = [event("exercise_completed", "a0"), event("hint_delivered", "a0", level="explanation"),
            event("exercise_completed", "a1")]
    assert compute(attempt(1), done)["hint_dependency"]["value"] == 0.5
    assert compute(attempt(1), done + [event("exercise_completed", "a2")])["hint_dependency"]["value"] < 0.5


def test_retry_acceptance_ignores_offers_with_no_decision():
    offers = [event("retry_offered"), event("retry_offered")]
    assert compute(attempt(1), offers)["retry_acceptance"]["value"] is None
    assert compute(attempt(1), offers + [event("retry_accepted")])["retry_acceptance"]["value"] == 1


def test_strategy_outcomes():
    delivered = [event("strategy_delivered", "a0", strategy="guided_hint", concept_id="aux_am")]
    out = compute(attempt(1, concept_checks=[check("aux_am")]), delivered)["teaching_effectiveness"]
    assert out["value"]["guided_hint"]["value"] == 1 and "not causal" in out["note"]


def test_two_real_attempts_through_the_pipeline():
    store = Store(":memory:")
    fix = {"original": "I am live", "suggested": "I live", "why": "x"}
    run("I am live in Jaipur", {"one_fix": fix, "patterns": [
        {"category": "tense", "concept_id": "aux_am", "original": "I am live", "suggested": "I live", "explanation": "x"}]},
        store=store)
    store_first = store.history("one")[0]
    assert store_first["patterns"][0]["id"] == "aux_am"
    import asyncio
    from backend.analysis.orchestrator import analyse
    from backend.app import text_transcription
    from .helpers import FakeLLM
    provider = FakeLLM({"concept_checks": [check("aux_am")]})
    out = asyncio.run(analyse({"transcription": text_transcription("I live in Jaipur", "r2"), "wav": None},
                              store, "one", {"fake": provider}))
    assert out["learning_progression"]["grammar_improvement"]["value"] == 1
    assert "aux_am" in provider.calls[0][1]["content"]
