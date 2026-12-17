"""Module 3: how Hindi and English are used together. Hindi is a resource."""
from .common import metric, missing, ratio
from .nlp import ngrams
from .speech_math import language_runs
from .tokens import lexical

TEXT = "transcript"
NAMES = ["hindi_nouns", "hindi_verbs", "english_to_hindi", "hindi_to_english", "intra_sentence_switches",
         "inter_sentence_switches", "hindi_noun_substitutions", "hindi_verb_substitutions", "hindi_sentences",
         "switches_after_pause", "completed_english_thoughts", "repeated_hindi_phrases"]
RULE = ("Only words labelled English or Hindi count towards switches. Proper nouns, shared, ambiguous, unknown "
        "and filler words are skipped, so they never create or break a switch.")


def analyse(tokens, sentences, pauses, has_audio, labelled, thresholds):
    if not labelled:
        return {"metrics": {n: missing("", "needs language labels", TEXT, "no LLM labels") for n in NAMES},
                "counting_rule": RULE, "learning_opportunities": []}
    hindi = [t for t in tokens if t["lang"] == "hindi"]
    switches = language_runs(tokens)
    spans = [[t for t in tokens if s["start"] <= t["i"] <= s["end"]] for s in sentences]
    which = {t["i"]: n for n, span in enumerate(spans) for t in span}

    def majority_english(token):
        span = spans[which[token["i"]]] if token["i"] in which else []
        return sum(t["lang"] == "english" for t in span) > sum(t["lang"] == "hindi" for t in span)

    count = lambda items, method: {**metric(len(items), "count", method, TEXT), "items": [t["text"] for t in items]}
    m = {
        "hindi_nouns": count([t for t in hindi if t["pos"] == "noun"], "Hindi tokens the LLM tagged as nouns"),
        "hindi_verbs": count([t for t in hindi if t["pos"] == "verb"], "Hindi tokens the LLM tagged as verbs"),
        "english_to_hindi": metric(sum(a["lang"] == "english" for a, _ in switches), "count", "E to H transitions", TEXT),
        "hindi_to_english": metric(sum(a["lang"] == "hindi" for a, _ in switches), "count", "H to E transitions", TEXT),
    }
    if spans:
        intra = sum(which.get(a["i"]) == which.get(b["i"]) for a, b in switches)
        m["intra_sentence_switches"] = metric(intra, "count", "both words in one sentence", TEXT)
        m["inter_sentence_switches"] = metric(len(switches) - intra, "count", "words in different sentences", TEXT)
        for pos in ("noun", "verb"):
            m[f"hindi_{pos}_substitutions"] = count([t for t in hindi if t["pos"] == pos and majority_english(t)],
                                                    f"Hindi {pos} inside a mostly English sentence")
        hindi_sentences = [s for s in sentences if s["language"] == "hindi" and s["kind"] != "abandoned"]
        m["hindi_sentences"] = metric(len(hindi_sentences), "sentences", "complete Hindi thoughts", TEXT)
        attempts = [s for s in sentences if s["language"] == "english"]
        m["completed_english_thoughts"] = ratio(sum(s["kind"] != "abandoned" for s in attempts), len(attempts),
                                                "share", "completed / attempted English sentences", TEXT)
    else:
        for name in ("intra_sentence_switches", "inter_sentence_switches", "hindi_noun_substitutions",
                     "hindi_verb_substitutions", "hindi_sentences", "completed_english_thoughts"):
            m[name] = missing("count", name, TEXT, "no sentence boundaries")
    known = [p for p in pauses if p["switch_after"] is not None]
    m["switches_after_pause"] = (ratio(sum(p["switch_after"] for p in known), len(known), "share",
                                       "pauses followed by a switch / pauses with known languages", "audio + transcript")
                                 if has_audio else missing("share", "pause then switch", "audio + transcript", "no audio"))
    repeated = ngrams([t["key"] for t in lexical(tokens) if t["lang"] == "hindi"], thresholds["ngram_max"])
    m["repeated_hindi_phrases"] = {**metric(len(repeated), "phrases", "Hindi n-grams seen twice or more", TEXT), "items": repeated}
    hints = []
    for name, skill in (("hindi_noun_substitutions", "English words for things she talks about"),
                        ("hindi_verb_substitutions", "English action words"),
                        ("hindi_sentences", "putting a full Hindi thought into simple English")):
        if (m[name].get("value") or 0) > 0:
            hints.append({"hypothesis": f"May help to practise {skill}", "evidence": name,
                          "note": "A hypothesis, not the reason she switched."})
    return {"metrics": m, "counting_rule": RULE, "learning_opportunities": hints}
