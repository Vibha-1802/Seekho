"""Progress: each new attempt against her previous one and her first. Recomputed from stored data only.

Claims are built here, in code, from comparison fields. Each claim keeps the data behind it.
No claim is made from a value that is missing in either attempt, and nothing is called "better"
just because it is faster, has fewer pauses or less Hindi.
"""
import re

from ..text import describe, tokenize
from .common import num

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
METRICS = [("speaking_rate", "words/min"), ("articulation_rate", "words/min"), ("response_latency", "s"),
           ("pause_frequency", "per min"), ("pause_mean", "s"), ("pause_max", "s"), ("filler_frequency", "per min"),
           ("english_ratio", "%"), ("hindi_ratio", "%"), ("switching_frequency", "per min"), ("self_corrections", "events"),
           ("long_pauses", "pauses"), ("speech_duration", "s")]
PRIORITY = ["hindi_to_english", "fix_applied", "grammar_corrected", "more_english_sentences", "new_words",
            "fewer_long_stops", "self_correction"]
WHEN = {"previous": ("Last time", "पिछली बार"), "first": ("In your first try", "अपनी पहली कोशिश में")}


def keys(text):
    return [describe(w)["key"] for w in tokenize(text or "")]


def contains(text, phrase):
    """True when the phrase's words appear in order in the text."""
    t, p = keys(text), keys(phrase)
    return bool(p) and any(t[i:i + len(p)] == p for i in range(len(t) - len(p) + 1))


def metric_deltas(now, then):
    out = {}
    for name, unit in METRICS:
        a, b = (then.get("speech_features") or {}).get(name), (now.get("speech_features") or {}).get(name)
        if a is None or b is None:
            missing = "earlier attempt" if a is None else "this attempt"
            out[name] = {"then": a, "now": b, "unit": unit, "status": "skipped", "reason": f"no value in the {missing}"}
        else:
            out[name] = {"then": a, "now": b, "delta": round(b - a, 4), "unit": unit, "status": "compared",
                         "working": f"{num(b)} − {num(a)} = {num(b - a)} {unit}"}
    return out


def grammar(now, then):
    """By stable concept ID. A concept with no chance to use it is not counted as learned."""
    before = {p["id"]: p for p in then.get("patterns", [])}
    present = {p["id"] for p in now.get("patterns", [])}
    checks = {c["concept_id"]: c for c in now.get("concept_checks", [])}
    out = {"corrected": [], "still_present": [], "new": sorted(present - set(before)), "no_comparable_opportunity": []}
    for cid, p in before.items():
        if cid in present:
            out["still_present"].append(cid)
        elif checks.get(cid, {}).get("had_opportunity") and checks[cid].get("used_correctly"):
            out["corrected"].append({"id": cid, "phrase": next((o["suggested"] for o in p.get("occurrences", [])), None)})
        else:
            out["no_comparable_opportunity"].append(cid)
    out["occurrences"] = {"then": sum(p.get("count", 0) for p in then.get("patterns", [])),
                          "now": sum(p.get("count", 0) for p in now.get("patterns", []))}
    return out


def fix_applied(now, then):
    fix = (then.get("feedback") or {}).get("try_this")
    if not fix:
        return {"status": "none", "reason": "no fix was suggested in that attempt"}
    text = now.get("confirmed_transcript") or now.get("reconciled_transcript") or ""
    concept = then.get("fix_concept")
    if contains(text, fix["suggested"]):
        return {"status": "applied", "phrase": fix["suggested"], "evidence": "the suggested words appear in this transcript"}
    check = next((c for c in now.get("concept_checks", []) if c["concept_id"] == concept), None)
    if concept and concept in {p["id"] for p in now.get("patterns", [])}:
        return {"status": "not_yet", "phrase": fix["suggested"], "evidence": f"concept {concept} still found"}
    if check and check["had_opportunity"] and check["used_correctly"]:
        return {"status": "applied", "phrase": fix["suggested"], "evidence": f"LLM concept check: {concept} used correctly"}
    return {"status": "no_opportunity", "phrase": fix["suggested"], "evidence": "no comparable sentence this time"}


def hindi_to_english(now, then, kind, threshold, similarity):
    """A Hindi thought from then, said in English now, with the meaning kept."""
    before, after = then.get("thoughts", []), now.get("thoughts", [])
    text = now.get("confirmed_transcript") or now.get("reconciled_transcript") or ""
    found = []
    for r in now.get("rethought", []):
        if r.get("against", "previous") != kind or r["previous_id"] >= len(before) or r["current_id"] >= len(after):
            continue
        a, b = before[r["previous_id"]], after[r["current_id"]]
        was_hindi = a.get("language") != "english" and bool(DEVANAGARI.search(a["original"]))
        now_english = b.get("language") == "english" and not DEVANAGARI.search(b["original"]) and contains(text, b["original"])
        score = similarity(a["meaning"], b["meaning"]) if similarity else None
        kept = r["meaning_kept"] and not r.get("information_changed") and (score is None or score >= threshold)
        found.append({"then": a["original"], "now": b["original"], "similarity": score, "llm_meaning_kept": r["meaning_kept"],
                      "verification": "embedding similarity and LLM" if score is not None else "LLM only (embedding model not installed)",
                      "counts": was_hindi and now_english and kept})
    return found


def compare(now, then, kind, threshold, similarity=None):
    done_then, done_now = then.get("completed_english") or {}, now.get("completed_english") or {}
    lemmas_then, lemmas_now = set(then.get("english_lemmas", [])), set(now.get("english_lemmas", []))
    return {
        "kind": kind, "attempt": now["id"], "other": then["id"],
        "metrics": metric_deltas(now, then),
        "grammar": grammar(now, then),
        "fix_from_then": fix_applied(now, then),
        "hindi_to_english": hindi_to_english(now, then, kind, threshold, similarity),
        "completed_english": {"then": done_then.get("numerator"), "now": done_now.get("numerator"),
                              "attempted_then": done_then.get("denominator"), "attempted_now": done_now.get("denominator")},
        "english_words": {"then": then.get("english_words"), "now": now.get("english_words")},
        "vocabulary": {"new_english_words": sorted(lemmas_now - lemmas_then), "unique_then": len(lemmas_then),
                       "unique_now": len(lemmas_now), "note": "Longer answers use more words; this is length sensitive."},
        "topics": {"then": sorted({t["topic"] for t in then.get("thoughts", [])}),
                   "now": sorted({t["topic"] for t in now.get("thoughts", [])})},
    }


def _claim(kind_of, when, en, hi, data):
    return {"type": kind_of, "since": when, "text": en, "hi": hi, "data": data}


def claims_from(rec):
    """Every win this comparison can support, with the fields behind it."""
    when = rec["kind"]
    since_en, since_hi = WHEN[when]
    out = []
    for h in rec["hindi_to_english"]:
        if h["counts"]:
            out.append(_claim("hindi_to_english", when,
                              f"{since_en} you said '{h['then']}'. This time you said '{h['now']}' in English, all by yourself.",
                              [{"text": f"{since_hi} आपने कहा था:", "lang": "hi", "role": "explanation"},
                               {"text": h["then"], "lang": "hi", "role": "original"},
                               {"text": "इस बार आपने खुद अंग्रेज़ी में कहा:", "lang": "hi", "role": "explanation"},
                               {"text": h["now"], "lang": "en", "role": "target"}],
                              {"field": f"comparison[{when}].hindi_to_english", **h}))
    fix = rec["fix_from_then"]
    if fix["status"] == "applied":
        out.append(_claim("fix_applied", when, f"You used '{fix['phrase']}' this time, just like we practised.",
                          [{"text": "इस बार आपने वैसे ही कहा, जैसे हमने अभ्यास किया था:", "lang": "hi", "role": "explanation"},
                           {"text": fix["phrase"], "lang": "en", "role": "target"}],
                          {"field": f"comparison[{when}].fix_from_then", **fix}))
    for c in rec["grammar"]["corrected"]:
        if c["phrase"] and c["phrase"] != fix.get("phrase"):
            out.append(_claim("grammar_corrected", when, f"This time you said '{c['phrase']}' smoothly.",
                              [{"text": "इस बार आपने यह आसानी से कहा:", "lang": "hi", "role": "explanation"},
                               {"text": c["phrase"], "lang": "en", "role": "target"}],
                              {"field": f"comparison[{when}].grammar.corrected", **c}))
    done = rec["completed_english"]
    if done["then"] is not None and done["now"] is not None and done["now"] > done["then"]:
        d = done["now"] - done["then"]
        out.append(_claim("more_english_sentences", when,
                          f"You finished {d} more sentence{'s' if d > 1 else ''} completely in English.",
                          [{"text": f"इस बार आपने {d} वाक्य और पूरे अंग्रेज़ी में बोले।", "lang": "hi", "role": "explanation"}],
                          {"field": f"comparison[{when}].completed_english", **done, "working": f"{done['now']} − {done['then']} = {d}"}))
    new = rec["vocabulary"]["new_english_words"]
    if len(new) >= 3:
        words = ", ".join(new[:3])
        out.append(_claim("new_words", when, f"You used new words this time: {words}.",
                          [{"text": "इस बार आपने नए शब्द बोले:", "lang": "hi", "role": "explanation"},
                           {"text": words, "lang": "en", "role": "target"}],
                          {"field": f"comparison[{when}].vocabulary.new_english_words", "words": new,
                           "note": rec["vocabulary"]["note"]}))
    m = rec["metrics"]
    stops, talk = m["long_pauses"], m["speech_duration"]
    if (stops["status"] == "compared" and stops["then"] >= 1 and stops["now"] < stops["then"]
            and talk["status"] == "compared" and talk["now"] >= 0.8 * talk["then"]):
        out.append(_claim("fewer_long_stops", when, "You kept going with fewer long stops this time.",
                          [{"text": "इस बार आप कम रुकीं और बोलती रहीं।", "lang": "hi", "role": "explanation"}],
                          {"field": f"comparison[{when}].metrics.long_pauses", "long_pauses": stops, "speech_duration": talk}))
    sc = m["self_corrections"]
    if sc["status"] == "compared" and sc["now"] >= 1 and sc["now"] > sc["then"]:
        out.append(_claim("self_correction", when, "You caught one of your own sentences and fixed it yourself.",
                          [{"text": "आपने खुद अपनी बात पकड़ी और उसे ठीक किया।", "lang": "hi", "role": "explanation"}],
                          {"field": f"comparison[{when}].metrics.self_corrections", **sc}))
    return out


def bigger_sentences(rec):
    """Raw grammar counts rose while she attempted more English: say so kindly, never "worse"."""
    g, done, words = rec["grammar"]["occurrences"], rec["completed_english"], rec["english_words"]
    tried_more = ((done["attempted_now"] or 0) > (done["attempted_then"] or 0)
                  or (words["now"] or 0) > (words["then"] or 0))
    return g["now"] > g["then"] and tried_more


def effort(now, previous_rec):
    """Only true facts, for when nothing measurably improved."""
    lines = [("You tried again.", "आपने फिर से कोशिश की।", {"field": "attempt_number"})]
    s = (now.get("speech_features") or {}).get("speech_duration")
    words = now.get("word_count")
    if s:
        lines.append((f"You spoke for {round(s)} seconds.", f"आप {round(s)} सेकंड तक बोलीं।",
                      {"field": "speech_features.speech_duration", "value": s}))
    elif words:
        lines.append((f"You said {words} words.", f"आपने {words} शब्द कहे।", {"field": "word_count", "value": words}))
    shared = set(previous_rec["topics"]["then"]) & set(previous_rec["topics"]["now"]) if previous_rec else set()
    if shared:
        lines.append(("You kept your own ideas.", "आपने अपने ही विचार रखे।",
                      {"field": "comparison[previous].topics", "shared": sorted(shared)}))
    return [_claim("effort", "previous", en, [{"text": hi, "lang": "hi", "role": "explanation"}], data) for en, hi, data in lines]


def progress(history, now, threshold, similarity=None):
    """Comparison records and the card. history: earlier attempts, oldest first."""
    if not history:
        return {"baseline": True, "attempt_number": 1, "records": [], "wins": [], "effort": [], "bigger_sentences": False,
                "message": "This is your first try. We will keep it, so next time you can see how far you have come.",
                "message_hi": "यह आपकी पहली कोशिश है। हम इसे संभालकर रखेंगे, ताकि अगली बार आप देख सकें कि आप कितना आगे आईं।",
                "candidates": []}
    records = [compare(now, history[-1], "previous", threshold, similarity)]
    if len(history) > 1:
        records.append(compare(now, history[0], "first", threshold, similarity))
    candidates = [c for r in records for c in claims_from(r)]
    wins, seen = [], set()
    for kind in PRIORITY:
        for c in sorted((c for c in candidates if c["type"] == kind), key=lambda c: c["since"] != "previous"):
            if kind not in seen and len(wins) < 3:
                wins.append(c)
                seen.add(kind)
    return {"baseline": False, "attempt_number": len(history) + 1, "records": records, "wins": wins,
            "effort": [] if wins else effort(now, records[0]), "bigger_sentences": bigger_sentences(records[0]),
            "candidates": candidates}
