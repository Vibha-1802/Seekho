"""Module 6: comparisons across attempts. Needs real history; never invents it."""
from .common import metric, ratio
from .embeddings import similarity as embedding_similarity

STRATEGIES = ["direct_explanation", "guided_hint", "hindi_to_english_scaffolding", "sentence_completion",
              "self_discovery", "example_based", "independent_practice"]
HINT_LEVELS = ["before_assistance", "minimal_hint", "explanation", "full_answer"]
EVENT_TYPES = ["strategy_delivered", "hint_requested", "hint_delivered", "retry_offered", "retry_accepted",
               "retry_declined", "exercise_completed", "game_hint"]
MEASURES = ["grammar_improvement", "vocabulary_retention", "independent_correction", "hint_dependency",
            "hindi_to_english_progression", "repeated_learning_gaps", "knowledge_transfer", "meaning_preservation",
            "retry_acceptance", "teaching_effectiveness"]
SOURCE = "attempt history"


def _none(reason):
    return {"value": None, "status": "unavailable", "reason": reason, "source": SOURCE}


def history_for_llm(history):
    """What the LLM needs to check this answer against earlier ones."""
    if not history:
        return {}
    concepts = sorted({p["id"] for a in history for p in a.get("patterns", [])})
    words = sorted({w for a in history for w in a.get("introduced_words", [])})
    listed = lambda a: [{"id": i, "original": t["original"], "meaning": t["meaning"]} for i, t in enumerate(a.get("thoughts", []))]
    out = {"concept_ids": concepts, "introduced_words": words, "previous_thoughts": listed(history[-1])}
    if len(history) > 1:
        out["first_thoughts"] = listed(history[0])
    return out


def introduced_words(fix):
    if not fix:
        return []
    had = {w.strip(".,!?").lower() for w in fix["original"].split()}
    return [w for w in (x.strip(".,!?").lower() for x in fix["suggested"].split()) if w and w not in had]


def grammar_and_gaps(history, current, events):
    """Improvement, independent correction, gaps and transfer from concept checks."""
    checks = {c["concept_id"]: c for c in current.get("concept_checks", [])}
    first_seen = {}
    for a in history:
        for p in a.get("patterns", []):
            first_seen.setdefault(p["id"], a)
    opportunities = {k: c for k, c in checks.items() if k in first_seen and c["had_opportunity"]}
    right = [k for k, c in opportunities.items() if c["used_correctly"]]
    hinted = any(e["type"] == "hint_delivered" and e["attempt"] == current["id"] for e in events)
    novel = [k for k in opportunities if first_seen[k]["exercise"] != current["exercise"]]
    gaps = {}
    for concept, origin in first_seen.items():
        gaps[concept] = {"opportunities": 0, "unresolved": 0, "independent": 0, "prompted": 0,
                         "first_attempt": origin["id"], "latest_attempt": origin["id"]}
    for attempt in history[1:] + [current]:
        was_hinted = any(e["type"] == "hint_delivered" and e["attempt"] == attempt["id"] for e in events)
        for c in attempt.get("concept_checks", []):
            gap = gaps.get(c["concept_id"])
            if not gap or not c["had_opportunity"]:
                continue
            gap["opportunities"] += 1
            gap["latest_attempt"] = attempt["id"]
            gap["unresolved" if not c["used_correctly"] else "prompted" if was_hinted else "independent"] += 1
    method = "concept checks on comparable opportunities"
    return {
        "grammar_improvement": ratio(len(right), len(opportunities), "share", "corrected / had opportunity", SOURCE),
        "independent_correction": {**ratio(0 if hinted else len(right), len(opportunities), "share",
                                           "corrected without hints / opportunities", SOURCE),
                                   "level": "explanation" if hinted else "before_assistance", "levels": HINT_LEVELS},
        "repeated_learning_gaps": {"value": sum(g["unresolved"] > 0 for g in gaps.values()), "status": "ok",
                                   "source": SOURCE, "method": method, "concepts": gaps},
        "knowledge_transfer": (ratio(sum(k in right for k in novel), len(novel), "share",
                                     "successful novel applications / novel opportunities", SOURCE)
                               if novel else _none("no opportunity in a different exercise yet")),
    }


def vocabulary_retention(history, current, events):
    taught = {w: a for a in history for w in a.get("introduced_words", [])}
    checks = [c for c in current.get("word_checks", []) if c["word"].lower() in taught and c["had_opportunity"]]
    used = [c for c in checks if c["reused"]]
    hinted = any(e["type"] == "hint_delivered" and e["attempt"] == current["id"] for e in events)
    kinds = {"immediate": 0, "delayed": 0, "prompted": 0, "independent": 0}
    for c in used:
        gap = current["created"] - taught[c["word"].lower()]["created"]
        kinds["delayed" if gap >= 86400 else "immediate"] += 1
        kinds["prompted" if hinted else "independent"] += 1
    return {**ratio(len(used), len(checks), "share", "introduced words reused / words with a reuse opportunity", SOURCE),
            "kinds": kinds, "note": "Immediate repetition says nothing about long-term memory."}


def meaning_measures(history, current, threshold, similarity=embedding_similarity):
    previous = history[-1].get("thoughts", [])
    now = current.get("thoughts", [])
    pairs, unavailable = [], False
    for r in current.get("rethought", []):
        if r.get("against", "previous") != "previous":
            continue
        if r["previous_id"] >= len(previous) or r["current_id"] >= len(now) or r["information_changed"]:
            continue
        before, after = previous[r["previous_id"]], now[r["current_id"]]
        score = similarity(before["meaning"], after["meaning"])
        unavailable |= score is None
        pairs.append({"before": before, "after": after, "similarity": score,
                      "kept": score is not None and score >= threshold and r["meaning_kept"]})
    if unavailable:
        reason = "embedding model not installed (pip install -r backend/requirements-optional.txt)"
        return {"meaning_preservation": _none(reason), "hindi_to_english_progression": _none(reason)}
    hindi = [p for p in pairs if p["before"]["language"] != "english"]
    method = f"cosine similarity >= {threshold} and LLM verification"
    return {
        "meaning_preservation": {**ratio(sum(p["kept"] for p in pairs), len(pairs), "share",
                                         f"thoughts retained / attempted again; {method}", SOURCE), "pairs": pairs},
        "hindi_to_english_progression": ratio(sum(p["kept"] and p["after"]["language"] == "english" for p in hindi),
                                              len(hindi), "share",
                                              f"Hindi thoughts now in English with meaning / attempted again; {method}", SOURCE),
    }


def hint_dependency(events):
    done = {e["attempt"] for e in events if e["type"] == "exercise_completed"}
    requested = [e for e in events if e["type"] == "hint_requested"]
    delivered = [e for e in events if e["type"] == "hint_delivered"]
    needed = {e["attempt"] for e in delivered} & done
    if not requested and not delivered:
        return _none("no hint has been offered or requested, so dependence cannot be judged")
    return {**ratio(len(needed), len(done), "share", "completed exercises needing hints / completed", "app events"),
            "requested": len(requested), "delivered": len(delivered),
            "types": sorted({e["data"].get("hint_type") for e in delivered if e["data"].get("hint_type")}),
            "levels": sorted({e["data"].get("level") for e in delivered if e["data"].get("level")})}


def retry_acceptance(events):
    """An offer with no recorded decision is left out: leaving is not refusing."""
    accepted = sum(e["type"] == "retry_accepted" for e in events)
    declined = sum(e["type"] == "retry_declined" for e in events)
    return ratio(accepted, accepted + declined, "share", "accepted / offers with a decision", "app events")


def teaching_effectiveness(history, current, events):
    """Observed outcomes after each strategy. No claim that the strategy caused them."""
    checks = {c["concept_id"]: c for a in history[1:] + [current] for c in a.get("concept_checks", []) if c["had_opportunity"]}
    totals = {}
    for e in events:
        strategy, concept = e["data"].get("strategy"), e["data"].get("concept_id")
        if e["type"] != "strategy_delivered" or strategy not in STRATEGIES or concept not in checks:
            continue
        t = totals.setdefault(strategy, [0, 0])
        t[0] += checks[concept]["used_correctly"]
        t[1] += 1
    if not totals:
        return _none("no delivered strategy has had a later opportunity")
    return {"value": {k: ratio(a, b, "share", "successes / later opportunities", SOURCE) for k, (a, b) in totals.items()},
            "status": "ok", "source": SOURCE, "note": "Observed proportions, not causal effects."}


def compute(history, current, events, threshold, similarity=embedding_similarity):
    """history: earlier attempts, oldest first. current: this attempt."""
    if not history:
        out = {m: _none("insufficient history") for m in MEASURES}
        return {**out, "attempt_number": 1}
    return {
        "attempt_number": len(history) + 1,
        **grammar_and_gaps(history, current, events),
        "vocabulary_retention": vocabulary_retention(history, current, events),
        **meaning_measures(history, current, threshold, similarity),
        "hint_dependency": hint_dependency(events),
        "retry_acceptance": retry_acceptance(events),
        "teaching_effectiveness": teaching_effectiveness(history, current, events),
    }
