"""Pattern recognition: feature vector, proportions, Beta-Binomial, support indices.

Everything here is a heuristic on observed events, not a trained classifier.
"""
from scipy.stats import beta

from .common import metric, num
from .tokens import find, lexical, span_info

CORRELATION_NOTE = "Speech events within one recording are likely correlated, so intervals are too narrow."


def smooth(k, n, alpha=1.0, b=1.0):
    """Beta-Binomial posterior. With no observations only the prior is shown."""
    prior = {"alpha": alpha, "beta": b, "mean": alpha / (alpha + b)}
    if not n:
        return {"k": k, "n": n, "status": "unavailable", "raw": None, "posterior": None, "mean": None,
                "credible_interval_95": None, "prior": prior, "caveat": "No observations; prior shown only."}
    pa, pb = k + alpha, n - k + b
    return {"k": k, "n": n, "status": "ok", "raw": k / n, "prior": prior, "posterior": {"alpha": pa, "beta": pb},
            "working": f"observed {k} ÷ {n} = {num(k / n)}; smoothed ({k} + {num(alpha)}) ÷ ({n} + {num(alpha)} + {num(b)}) "
                       f"= {num(pa)} ÷ {num(pa + pb)} = {num(pa / (pa + pb))}",
            "mean": pa / (pa + pb), "credible_interval_95": [float(beta.ppf(q, pa, pb)) for q in (0.025, 0.975)],
            "caveat": ("Very small sample. " if n < 10 else "") + CORRELATION_NOTE}


def proportion(definition, k, n, excluded, evidence, limitation):
    return {"definition": definition, "numerator": k, "denominator": n, "excluded_uncertain": excluded,
            "observed_proportion": k / n if n else None, "sample_size": n,
            "working": f"{k} ÷ {n} = {num(k / n)}" if n else f"{k} ÷ 0: no observations",
            "status": "ok" if n else "unavailable", "evidence": evidence, "limitations": limitation}


def conditional(tokens, pauses, has_audio, events, restarts, sentences, grammar, labelled):
    """Sections 9.3 A to F."""
    known = [p for p in pauses if p["switch_after"] is not None]
    switch_pauses = sum(p["switch_after"] for p in known)
    # A is P(pause before switch | switch): the denominator is switches.
    core = [t for t in tokens if t["lang"] in ("english", "hindi")]
    timed = [(a, b) for a, b in zip(core, core[1:]) if a["lang"] != b["lang"]]
    usable = [(a, b) for a, b in timed if has_audio and a["end_ms"] is not None and b["start_ms"] is not None]
    paused = [1 for a, b in usable if any(p["start"] >= a["end_ms"] / 1000 - 0.25 and p["end"] <= b["start_ms"] / 1000 + 0.25 for p in pauses)]
    hindi = [t for t in tokens if t["lang"] == "hindi" and not t["uncertain"]]
    repairs = [e for e in events if e["type"] in ("self_correction", "false_start")]
    opportunity = len(repairs) + len(restarts)
    fixed = sum(e["type"] == "self_correction" for e in repairs)
    attempts = [s for s in sentences if s["language"] == "english"]
    out = {
        "A_pause_before_switch": proportion("switches preceded by a qualifying pause / switches with known pause status",
                                            len(paused), len(usable), len(timed) - len(usable),
                                            [f"{switch_pauses} of {len(known)} pauses were followed by a switch"],
                                            "needs audio and word times"),
        "B_hindi_noun": proportion("Hindi nouns / classified Hindi tokens", sum(t["pos"] == "noun" for t in hindi),
                                   len(hindi) if labelled else 0, sum(t["uncertain"] for t in tokens),
                                   [t["text"] for t in hindi if t["pos"] == "noun"], "word classes come from the LLM"),
        "C_hindi_verb": proportion("Hindi verbs / classified Hindi tokens", sum(t["pos"] == "verb" for t in hindi),
                                   len(hindi) if labelled else 0, sum(t["uncertain"] for t in tokens),
                                   [t["text"] for t in hindi if t["pos"] == "verb"], "word classes come from the LLM"),
        "D_self_correction": proportion("self-corrections / repair opportunities (restarts and corrections)", fixed,
                                        opportunity, 0, [e["quote"] for e in repairs] + restarts, "opportunities may be missed"),
        "E_completed_english": proportion("completed English thoughts / attempted English thoughts",
                                          sum(s["kind"] != "abandoned" for s in attempts), len(attempts), 0, [],
                                          "sentence boundaries come from the LLM"),
        "F_recurring_grammar": {},
    }
    n_sentences = len(sentences)
    for g in grammar:
        affected = len({next((n for n, s in enumerate(sentences) if o["token_span"] and s["start"] <= o["token_span"][0] <= s["end"]), -1)
                        for o in g["occurrences"]} - {-1})
        out["F_recurring_grammar"][g["id"]] = proportion(
            "sentences with this pattern / sentences", affected, n_sentences, int(g["uncertainty"]),
            [o["original"] for o in g["occurrences"]], "every sentence is treated as an opportunity, which overstates it")
    return out


def normalise(value, bounds):
    low, high = bounds
    return min(1.0, max(0.0, (value - low) / (high - low)))


def feature(name, raw, unit, source, bounds, evidence=(), limitation=""):
    norm = None if raw is None else (normalise(raw, bounds[name]) if name in bounds else min(1.0, max(0.0, raw)))
    if raw is None:
        working = "no evidence"
    elif name in bounds:
        low, high = bounds[name]
        working = f"clip(({num(raw)} − {num(low)}) ÷ ({num(high)} − {num(low)})) = {num(norm)}"
    else:
        working = f"already a 0–1 share: {num(norm)}"
    return {"raw": raw, "normalised": norm, "working": working, "unit": unit, "source": source, "available": raw is not None,
            "evidence": list(evidence), "limitations": limitation}


def feature_vector(math, hinglish, linguistic, behaviour, events, proportions, sentences, tokens, bounds, labelled, has_llm, applied=None):
    m, h = math["metrics"], hinglish["metrics"]
    value = lambda group, name: group.get(name, {}).get("value")
    f = {}

    def add(name, raw, unit, source, evidence=(), limitation=""):
        f[name] = feature(name, raw, unit, source, bounds, evidence, limitation)

    for name in ("speaking_rate", "articulation_rate", "response_latency", "pause_frequency", "pause_mean",
                 "pause_max", "pause_std", "filler_frequency", "switching_frequency"):
        add(name, value(m, name), m[name]["unit"], m[name]["source"])
    for name, key in (("speech_occupancy", "speech_occupancy"), ("english_ratio", "english_ratio"),
                      ("hindi_ratio", "hindi_ratio"), ("unclassified_ratio", "unclassified_ratio")):
        raw = value(m, key)
        add(name, None if raw is None else raw / 100, "proportion", m[key]["source"])
    s_to_s = value(m, "speech_to_silence")
    add("speech_to_silence", None if s_to_s is None else s_to_s / (1 + s_to_s), "S/(S+Q)", "audio")
    p = lambda key: proportions[key]["observed_proportion"]
    add("switch_after_pause", p("A_pause_before_switch"), "proportion", "audio + transcript")
    words = len(lexical(tokens))
    share = lambda n: None if n is None or not words else n / words
    add("hindi_noun_substitution", share(value(h, "hindi_noun_substitutions")), "per word", "transcript")
    add("hindi_verb_substitution", share(value(h, "hindi_verb_substitutions")), "per word", "transcript")
    add("repeated_hindi_phrases", value(h, "repeated_hindi_phrases"), "phrases", "transcript")
    total = len(sentences)
    abandoned = sum(s["kind"] == "abandoned" for s in sentences)
    add("incomplete_thoughts", abandoned / total if total else None, "per sentence", "transcript")
    add("false_starts", min(1, value(m, "false_starts") / max(total, 1)) if has_llm else None, "per sentence", "transcript + audio")
    add("repetitions", share(len(math["metrics"]["false_starts"]["immediate_restarts"])), "per word", "transcript")
    add("self_correction", p("D_self_correction"), "proportion", "transcript")
    add("completed_thoughts", p("E_completed_english"), "proportion", "transcript")
    grammar = linguistic["patterns"]
    add("recurring_grammar", (sum(g["count"] > 1 or g["seen_before"] for g in grammar) / len(grammar) if grammar else 0.0)
        if has_llm else None, "share of patterns", "transcript")
    add("unresolved_grammar", min(1, sum(g["count"] for g in grammar if g["status"] == "unresolved") / max(total, 1))
        if has_llm and total else None, "per sentence", "transcript")
    add("grammar_meaning_interference", (sum(g["affects_communication"] for g in grammar) / len(grammar) if grammar else 0.0)
        if has_llm else None, "share of patterns", "transcript")
    add("vocabulary_diversity", linguistic["vocabulary"]["ttr"]["value"], "TTR", "transcript", limitation="length sensitive")

    count = lambda kind: sum(e["type"] == kind and find(tokens, e["quote"]) is not None for e in events) if has_llm else None
    signals = [o["signal"] for o in behaviour["observations"]]
    add("explicit_help", count("help_request"), "statements", "explicit statement")
    add("explicit_vocabulary_help", count("vocabulary_help_request"), "statements", "explicit statement")
    add("explicit_discomfort", None if not has_llm else count("lack_of_confidence") + signals.count("explicit_not_know_english"),
        "statements", "explicit statement")
    add("explicit_reassurance", count("reassurance_request"), "statements", "explicit statement")
    add("explicit_fluency_request", count("fluency_request"), "statements", "explicit statement")
    add("explicit_harder", count("harder_exercise_request"), "statements", "explicit statement")
    add("apologies", count("apology"), "statements", "explicit statement")
    add("independent_completion", 1.0 if "completed_without_assistance" in signals else None, "flag", "app event")

    # Derived inputs for the indices.
    difficulty = count("retrieval_difficulty")
    subs = [f["hindi_noun_substitution"]["raw"], f["hindi_verb_substitution"]["raw"]]
    add("hindi_substitution_retrieval", None if difficulty is None or None in subs else (min(1.0, sum(subs)) if difficulty else 0.0),
        "per word", "transcript", limitation="counts only when she showed difficulty finding words")
    add("incomplete_lexical", f["incomplete_thoughts"]["raw"] if difficulty else (0.0 if has_llm and total else None),
        "per sentence", "transcript", limitation="incomplete thoughts alongside stated word difficulty")
    add("repeated_construction", min(1, count("repeated_construction") / max(total, 1)) if has_llm and total else None,
        "per sentence", "transcript")
    pauses = math["pauses"]
    ends = [span_info(tokens, e["quote"]) for e in events if e["type"] == "abandoned_sentence"]
    cut = [p_ for p_ in pauses if p_["placement"] == "within_sentence"]
    tied = [p_ for p_ in cut if any(i["start_ms"] is not None and abs(i["start_ms"] / 1000 - p_["end"]) < 2 for i in ends)]
    has_pauses = math["timeline"] is not None and bool(sentences)
    add("interrupted_abandoned", (len(tied) / len(cut) if cut else 0.0) if has_pauses else None, "share of pauses", "audio + transcript")
    confirmed = m["filled_pauses"]["value"]
    add("filler_hesitation", share(confirmed), "per word", "transcript")
    add("interruptions_affecting_completion", min(1, abandoned * len(cut) / max(total, 1)) if has_pauses else None,
        "per sentence", "audio + transcript")
    add("applied_concepts", applied, "proportion", "progression",
        limitation="earlier concepts used correctly here; needs an earlier attempt")
    return f




def support_index(name, weights, features, min_coverage, enough_words):
    used = {k: w for k, w in weights.items() if features.get(k, {}).get("normalised") is not None}
    total, available = sum(weights.values()), sum(used.values())
    coverage = available / total if total else 0
    ok = coverage >= min_coverage and enough_words and available > 0
    contributions = {k: w * features[k]["normalised"] / available for k, w in used.items()} if ok else {}
    terms = " + ".join(f"{num(w)} × {num(features[k]['normalised'])}" for k, w in used.items())
    working = (f"({terms}) ÷ {num(available)} = {num(sum(contributions.values()))}; coverage {num(available)} ÷ {num(total)} = {num(coverage)}"
               if ok else f"coverage {num(available)} ÷ {num(total)} = {num(coverage)}")
    return {"value": sum(contributions.values()) if ok else None, "status": "ok" if ok else "unavailable", "working": working,
            "reason": None if ok else "not enough words" if not enough_words else "coverage below the minimum",
            "features_used": {k: {"raw": features[k]["raw"], "normalised": features[k]["normalised"], "weight": w}
                              for k, w in used.items()},
            "weighted_contributions": contributions, "missing_features": sorted(set(weights) - set(used)),
            "coverage": round(coverage, 3), "supporting_observations": [e for k in used for e in features[k]["evidence"]],
            "limitations": "Heuristic weighted average, not a calibrated probability."}


def profile(indices, linguistic, hinglish, math, semantic, behaviour, unavailable):
    """One next step chosen by impact, recurrence, reliability, requests and strengths."""
    candidates = []
    for g in linguistic["patterns"]:
        if g["status"] != "unresolved" or g["uncertainty"]:
            continue
        rank = (3 * g["affects_communication"] + min(g["count"], 3) + g["seen_before"]
                + {"high": 2, "medium": 1, "low": 0}[g["evidence_reliability"]])
        candidates.append({"type": "grammar", "concept_id": g["id"], "label": g["explanation"], "rank": rank,
                           "why": {"affects_communication": g["affects_communication"], "count": g["count"],
                                   "seen_before": g["seen_before"], "reliability": g["evidence_reliability"]}})
    for hint in hinglish["learning_opportunities"]:
        rank = 2 + min(2, hinglish["metrics"][hint["evidence"]]["value"])
        candidates.append({"type": "expression", "concept_id": hint["evidence"], "label": hint["hypothesis"],
                           "rank": rank, "why": {"from": hint["evidence"]}})
    requested = {o["signal"] for o in behaviour["observations"]} & {"asked_for_help", "asked_for_harder"}
    for signal in requested:
        candidates.append({"type": "request", "concept_id": signal, "label": signal.replace("_", " "), "rank": 8,
                           "why": {"learner_asked": True}})
    candidates.sort(key=lambda c: -c["rank"])
    return {
        "strengths": semantic["strengths"], "linguistic_patterns": [g["id"] for g in linguistic["patterns"]],
        "speech_patterns": {k: math["metrics"][k]["value"] for k in ("speaking_rate", "pause_frequency", "filler_frequency")},
        "hindi_english_patterns": hinglish["learning_opportunities"],
        "semantics": {k: semantic[k]["value"] for k in ("communication_success", "clarity", "coherence")},
        "behaviour": [o["signal"] for o in behaviour["observations"]], "indices": indices,
        "coverage": {k: v["coverage"] for k, v in indices.items()}, "unavailable_features": unavailable,
        "candidate_learning_opportunities": candidates,
        "recommended_learning_opportunity": candidates[0] if candidates else None,
    }


def recognise(math, hinglish, linguistic, semantic, behaviour, events, sentences, tokens, weights, bounds,
              thresholds, labelled, has_llm, applied=None):
    restarts = math["metrics"]["false_starts"]["immediate_restarts"]
    has_audio = math["timeline"] is not None
    proportions = conditional(tokens, math["pauses"], has_audio, events, restarts, sentences, linguistic["patterns"], labelled)
    features = feature_vector(math, hinglish, linguistic, behaviour, events, proportions, sentences, tokens,
                              bounds, labelled, has_llm, applied)
    prior = (thresholds["bayes_prior_alpha"], thresholds["bayes_prior_beta"])
    bayes = {k: smooth(v["numerator"], v["denominator"], *prior) for k, v in proportions.items() if k != "F_recurring_grammar"}
    bayes["F_recurring_grammar"] = {k: smooth(v["numerator"], v["denominator"], *prior)
                                    for k, v in proportions["F_recurring_grammar"].items()}
    enough = len(lexical(tokens)) >= thresholds["min_words_for_indices"]
    indices = {name: support_index(name, w, features, thresholds["index_min_coverage"], enough) for name, w in weights.items()}
    unavailable = sorted(k for k, v in features.items() if not v["available"])
    coverage = metric(1 - len(unavailable) / len(features), "share", "available features / all features", "derived")
    return {"feature_vector": features, "conditional_proportions": proportions, "bayesian_estimates": bayes,
            "learner_support_indices": indices, "evidence_coverage": coverage, "unavailable_features": unavailable,
            "support_profile": profile(indices, linguistic, hinglish, math, semantic, behaviour, unavailable)}
