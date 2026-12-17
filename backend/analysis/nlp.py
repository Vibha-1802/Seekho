"""Evidence computed before the LLM runs: spaCy on English runs, n-grams, repeats."""
from collections import Counter
from functools import lru_cache

from .speech_math import immediate_restarts
from .tokens import lexical


@lru_cache(maxsize=1)
def english_model():
    try:
        import spacy
        return spacy.load("en_core_web_sm")
    except Exception:
        return None


def ngrams(keys, largest):
    counts = Counter(" ".join(keys[i:i + n]) for n in range(1, largest + 1) for i in range(len(keys) - n + 1))
    return {gram: c for gram, c in counts.items() if c > 1}


def english_runs(tokens):
    """Runs of Latin-script words. Before the LLM labels them this is a script test only."""
    runs, run = [], []
    for t in tokens:
        if t["script"] == "latin" and not t["filler"] and t["lang"] in ("english", "unknown", "proper"):
            run.append(t)
        elif not t["filler"]:
            runs.append(run)
            run = []
    runs.append(run)
    return [r for r in runs if len(r) >= 2]


def agreement_candidates(tokens):
    """Possible subject-verb problems. Candidates only; never shown on their own."""
    nlp = english_model()
    if not nlp:
        return []
    found = []
    for run in english_runs(tokens):
        doc = nlp(" ".join(t["text"] for t in run))
        for word in doc:
            subject = next((c for c in word.children if c.dep_ in ("nsubj", "nsubjpass")), None)
            aux = [c for c in word.children if c.dep_ in ("aux", "auxpass")]
            if word.tag_ == "VB" and any(a.lower_ in ("am", "is", "are") for a in aux):
                found.append({"type": "be_plus_base_verb", "text": f"{aux[0].text} {word.text}"})
            if subject and subject.lower_ in ("he", "she", "it") and any(a.lower_ in ("do", "have") for a in aux):
                found.append({"type": "subject_verb", "text": f"{subject.text} {aux[0].text} {word.text}"})
            if not subject or aux:
                continue
            third = subject.lower_ in ("he", "she", "it") or subject.tag_ == "NN"
            if third and word.tag_ == "VBP" or subject.lower_ in ("i", "we", "you", "they") and word.tag_ == "VBZ":
                found.append({"type": "subject_verb", "text": f"{subject.text} {word.text}"})
    return found


def lemmas(tokens):
    nlp = english_model()
    out = {}
    for run in english_runs(tokens) if nlp else []:
        doc = nlp(" ".join(t["text"] for t in run))
        by_text = {w.lower_: w.lemma_.lower() for w in doc}
        out.update({t["i"]: by_text.get(t["key"], t["key"]) for t in run})
    return out


def evidence(tokens, thresholds):
    keys = [t["key"] for t in lexical(tokens)]
    return {
        "tokens": [{"i": t["i"], "w": t["text"], **({"uncertain": True} if t["uncertain"] else {})} for t in tokens],
        "repeated_ngrams": ngrams(keys, thresholds["ngram_max"]),
        "immediate_restarts": immediate_restarts(tokens),
        "spacy_agreement_candidates": agreement_candidates(tokens),
    }
