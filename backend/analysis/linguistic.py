"""Module 1: grammar patterns and vocabulary."""
from collections import Counter

from .common import metric, missing, ratio
from .nlp import lemmas, ngrams
from .speech_math import language_runs
from .tokens import find, lexical, span_info

TEXT = "transcript"
FUNCTION_WORDS = set("a an the i you he she it we they me him her us them my your his our their is am are was were be been "
                     "to of in on at for with from and or but so if then that this these those do does did have has had "
                     "will would can could should not no yes as by".split())
CATEGORIES = ["articles", "subject_verb_agreement", "tense", "prepositions", "sentence_structure",
              "incomplete_sentence", "word_choice", "hindi_influence", "other_grammar"]


def patterns(tokens, found, events, sentences, seen, spacy_candidates, cross_verified):
    """Group repeats of one concept."""
    fixed = [find(tokens, e["quote"]) for e in events if e["type"] == "self_correction" and e.get("resolved")]
    grouped = {}
    for p in found:
        info = span_info(tokens, p["original"])
        group = grouped.setdefault(p["concept_id"], {
            "id": p["concept_id"], "category": p["category"], "subcategory": p["concept_id"],
            "explanation": p["explanation"], "occurrences": [], "affects_communication": False,
            "seen_before": p["concept_id"] in seen, "uncertainty": False, "status": "unresolved"})
        span = info["token_span"]
        self_fixed = bool(span) and any(f and f[0] <= span[1] + 3 and f[1] >= span[0] for f in fixed)
        sentence = next((s for s in sentences if span and s["start"] <= span[0] <= s["end"]), None)
        group["occurrences"].append({
            "original": p["original"], "suggested": p["suggested"], **info, "self_corrected": self_fixed,
            "natural_fragment": bool(sentence and sentence["kind"] == "natural_fragment")})
        group["affects_communication"] |= p["affects_communication"]
        group["uncertainty"] |= p["uncertain"] or info["uncertain"]
    for group in grouped.values():
        group["count"] = len(group["occurrences"])
        if all(o["self_corrected"] for o in group["occurrences"]):
            group["status"] = "self_corrected"
        supported = any(c["text"].lower() in o["original"].lower() for c in spacy_candidates for o in group["occurrences"])
        group["evidence_reliability"] = ("low" if group["uncertainty"] else
                                         "high" if cross_verified and supported else "medium")
    # A natural fragment is not an incomplete thought.
    return [g for g in grouped.values()
            if not (g["category"] == "incomplete_sentence" and all(o["natural_fragment"] for o in g["occurrences"]))]


def vocabulary(tokens, thresholds):
    base = lemmas(tokens)
    content = [t for t in lexical(tokens) if t["key"] not in FUNCTION_WORDS]
    forms = [base.get(t["i"], t["key"]) for t in content]
    counts = Counter(forms)
    english = [base.get(t["i"], t["key"]) for t in content if t["lang"] == "english"]
    note = "TTR depends on length; 30 seconds says nothing about proficiency."
    return {
        "total_lexical": metric(len(forms), "words", "content words, fillers and function words removed", TEXT),
        "unique_lexical": metric(len(counts), "words", "distinct lemmas (spaCy for English)", TEXT),
        "repeated_lexical": {word: c for word, c in counts.items() if c > 1},
        "ttr": {**ratio(len(counts), len(forms), "ratio", "unique / total lexical", TEXT), "note": note},
        "english_ttr": (ratio(len(set(english)), len(english), "ratio", "English only", TEXT)
                        if len(english) >= thresholds["min_english_words_for_ttr"]
                        else missing("ratio", "English only", TEXT, "too few English words")),
    }


def analyse(tokens, llm, sentences, events, seen, evidence, cross_verified, thresholds):
    out = {"vocabulary": vocabulary(tokens, thresholds),
           "repetition": {"repeated_ngrams": ngrams([t["key"] for t in lexical(tokens)], thresholds["ngram_max"]),
                          "immediate_restarts": evidence["immediate_restarts"]},
           "code_switching": metric(len(language_runs(tokens)), "switches", "English-Hindi transitions", TEXT)}
    if llm is None:
        out["patterns"], out["categories"] = [], {c: missing("patterns", "LLM + guard", TEXT, "no LLM result") for c in CATEGORIES}
        out["grammar"] = missing("patterns", "LLM + spaCy + guard", TEXT, "no LLM result")
        return out
    found = patterns(tokens, llm.get("patterns", []), events, sentences, seen,
                     evidence["spacy_agreement_candidates"], cross_verified)
    out["patterns"] = found
    out["grammar"] = metric(len(found), "patterns", "LLM patterns that passed the guard", TEXT)
    out["categories"] = {c: metric(sum(g["count"] for g in found if g["category"] == c), "occurrences",
                                   "LLM + guard", TEXT) for c in CATEGORIES}
    return out
