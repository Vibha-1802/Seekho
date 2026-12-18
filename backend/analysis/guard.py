"""False-correction guard. Every action is logged for the debug panel."""
import difflib
import json
import re

from ..settings import CONFIG, ROOT
from ..text import describe, tokenize
from .nlp import english_model
from .tokens import find, span_info

BANNED = ["wrong", "mistake", "mistakes", "bad", "fail", "failed", "failure", "incorrect", "error", "errors", "poor"]


def banned_words():
    blocked = json.loads((ROOT / "src/data/characters.json").read_text(encoding="utf-8"))["blockedWords"]
    return sorted(set(BANNED) | {w.lower() for w in blocked})


def unsafe(text, transcript=""):
    """Banned or score-like wording that she did not say herself."""
    said = transcript.lower()
    hits = [w for w in banned_words() if re.search(rf"\b{re.escape(w)}\b", text or "", re.I)
            and not re.search(rf"\b{re.escape(w)}\b", said)]
    if re.search(r"\d+\s*(/\s*\d+|%|out of\s+\d+)", text or ""):
        hits.append("score")
    return hits


HINDI_BANNED = ["गलत", "ग़लत", "गलती", "ग़लती", "गलतियाँ", "ग़लतियाँ", "बुरा", "बुरी", "असफल", "फेल", "फ़ेल", "खराब", "ख़राब"]


def unsafe_hindi(text):
    """Hindi words for wrong, mistake, bad and fail. Substring match: Devanagari has no \b."""
    return [w for w in HINDI_BANNED if w in (text or "")]


def _same(a, b):
    return [describe(w)["key"] for w in tokenize(a)] == [describe(w)["key"] for w in tokenize(b)]


def check_fix(fix, tokens, log, label="one_fix"):
    """The fix, or None if any rule rejects it."""
    if not fix:
        return None

    def drop(reason):
        log.append({"target": label, "action": "dropped", "original": fix["original"], "reason": reason})
        return None

    info = span_info(tokens, fix["original"])
    if info["token_span"] is None:
        return drop("original is not in the transcript")
    if _same(fix["original"], fix["suggested"]):
        return drop("suggestion is identical")
    if info["uncertain"]:
        return drop("transcript segment is uncertain")
    valid = json.loads((CONFIG / "indian_english.json").read_text(encoding="utf-8"))
    hit = next((v for v in valid if v.lower() in fix["original"].lower()), None)
    if hit:
        return drop(f"valid Indian English: {hit}")
    part = tokens[info["token_span"][0]:info["token_span"][1] + 1]
    if part and all(t["lang"] == "hindi" for t in part):
        return drop("Hindi is not an error")
    nlp = english_model()
    if nlp:  # contradiction check: the suggestion must not introduce a verb-agreement clash
        for word in nlp(fix["suggested"]):
            subject = next((c for c in word.children if c.dep_ == "nsubj"), None)
            if subject and subject.lower_ in ("he", "she", "it") and word.tag_ == "VBP" \
                    and not any(c.dep_ == "aux" for c in word.children):
                return drop("spaCy finds a verb-agreement clash in the suggestion")
    return {**fix, **info}


def new_names(text, transcript):
    """Capitalised names and places in text that she never said."""
    said = [describe(w)["key"] for w in tokenize(transcript)]
    nlp = english_model()
    if nlp:
        names = {t.text for e in nlp(text).ents if e.label_ in ("PERSON", "GPE", "LOC", "ORG", "NORP") for t in e}
    else:
        names = set()
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        names |= {w.strip(".,!?'\"") for w in sentence.split()[1:] if w[:1].isupper()}
    names -= {"I", "I'm", "I've", "I'd", "I'll", "English", "Hindi", ""}
    heard = lambda key: any(difflib.SequenceMatcher(None, key, s).ratio() >= 0.75 for s in said)
    return sorted(n for n in names if n[:1].isupper() and not heard(describe(n)["key"]))


DEVANAGARI = re.compile(r"[\u0900-\u097F]")
THIRD_PERSON = re.compile(r"\b(the learner|learner|she|her|hers)\b", re.I)


def not_english(text):
    """Learner-facing English must be in Latin letters; the goal is English, not Hindi."""
    return bool(text) and bool(DEVANAGARI.search(text))


LANGUAGE_NOTE = re.compile(r"\s*\b(in|into)\s+(hindi|english|hinglish)\b", re.I)


def one_of_each(text):
    """Drops sentences that only repeat an earlier one, e.g. a fact she said in Hindi and in English
    ("My name is Vibha. My name is Vibha in Hindi."). Returns the text and what was dropped."""
    kept, seen, dropped = [], set(), []
    for sentence in re.split(r"(?<=[.!?])\s+", (text or "").strip()):
        if not sentence:
            continue
        key = " ".join(re.findall(r"[a-z0-9']+", LANGUAGE_NOTE.sub("", sentence).lower()))
        if key and key in seen:
            dropped.append(sentence)
            continue
        seen.add(key)
        kept.append(sentence)
    return " ".join(kept), dropped


META = re.compile(r"\b(speaker|pauses?|hesitat\w*|filler\w*|says|mentions?|talks? about|adds? (more )?information|"
                  r"describes?|struggl\w*|trails? off)\b", re.I)
THIRD = re.compile(r"\b(she|her|he|his|the learner|learner)\b", re.I)


def meta_meaning(meaning):
    """A description of her speech ("She adds more information after a pause"), not her idea. Dropped."""
    return bool(META.search(meaning or ""))


def sayable(english):
    """English she could say herself: not a description of her and not about her in the third person."""
    return bool(english) and not META.search(english) and not THIRD.search(english)


PLACEHOLDER = re.compile(r"[\[\]{}<>]|_{2,}|\.\.\.|…|\b(something|someone|somewhere|xyz)\b", re.I)


def placeholder(text):
    """A blank to fill ("I like to [do something].") is not a sentence she can say."""
    return bool(PLACEHOLDER.search(text or ""))


def learner_text(analysis):
    """Every LLM field the learner may see."""
    fix = analysis.get("one_fix") or {}
    bridge = analysis.get("bridge") or {}
    return [analysis.get("strength_line", ""), analysis.get("upgraded_answer", ""), analysis.get("next_step", ""),
            analysis.get("next_step_simple", ""), fix.get("suggested", ""), fix.get("why", ""),
            fix.get("why_simple", ""), bridge.get("english", "")]


def apply(analysis, tokens, transcript):
    """Cleaned copy of the LLM analysis plus the log."""
    log, out = [], dict(analysis)
    out["patterns"] = [p for p in (check_fix(p, tokens, log, f"pattern {p['concept_id']}") for p in analysis.get("patterns", [])) if p]
    fix = check_fix(analysis.get("one_fix"), tokens, log)
    if fix and unsafe(f"{fix['suggested']} . {fix.get('why', '')}", transcript):
        log.append({"target": "one_fix", "action": "dropped", "reason": "banned wording"})
        fix = None
    if fix and (not_english(fix["suggested"]) or not_english(fix.get("why", ""))):
        log.append({"target": "one_fix", "action": "dropped", "reason": "suggestion is not in English"})
        fix = None
    if fix and placeholder(fix["suggested"]):
        log.append({"target": "one_fix", "action": "dropped", "reason": "suggestion has a blank to fill, not a sentence"})
        fix = None
    out["one_fix"] = fix
    bridge = analysis.get("bridge")
    if bridge and (find(tokens, bridge["hindi"]) is None or unsafe(bridge["english"], transcript)
                   or not_english(bridge["english"])):
        log.append({"target": "bridge", "action": "dropped",
                    "reason": "Hindi not in transcript, English part not in English, or banned wording"})
        out["bridge"] = None
    upgraded, repeats = one_of_each(analysis.get("upgraded_answer", ""))
    if repeats:
        log.append({"target": "upgraded_answer", "action": "removed repeated sentences", "reason": " | ".join(repeats)})
        out["upgraded_answer"] = upgraded
    added = new_names(upgraded, transcript) if upgraded else []
    if added or unsafe(upgraded, transcript) or not_english(upgraded):
        log.append({"target": "upgraded_answer", "action": "removed",
                    "reason": f"adds {', '.join(added)}" if added else "not in English" if not_english(upgraded)
                    else "banned wording"})
        out["upgraded_answer"] = ""
    for key in ("strength_line", "next_step", "next_step_simple"):
        text = out.get(key, "")
        if unsafe(text, transcript) or not_english(text) or THIRD_PERSON.search(text or ""):
            log.append({"target": key, "action": "replaced with default",
                        "reason": "banned wording, not in English, or not spoken to the learner"})
            out[key] = ""
    out["strengths"] = [s for s in out.get("strengths", []) if not unsafe(s["text"], transcript)]
    kept = []
    for t in out.get("thoughts", []):
        if meta_meaning(t.get("meaning")):
            log.append({"target": "thought", "action": "dropped", "reason": f"meaning describes her instead of saying her idea: {t['meaning'][:60]}"})
        else:
            kept.append(t)
    out["thoughts"] = kept
    bridge = out.get("bridge")
    if bridge and meta_meaning(bridge.get("english")):
        log.append({"target": "bridge", "action": "dropped", "reason": "English part describes her instead of saying it"})
        out["bridge"] = None
    hindi = dict(out.get("hindi") or {})
    for key in ("strength", "why", "next_step"):
        text = hindi.get(key, "")
        if text and (unsafe_hindi(text) or unsafe(text, transcript) or not DEVANAGARI.search(text)):
            log.append({"target": f"hindi.{key}", "action": "replaced with default",
                        "reason": "banned Hindi or English wording, or not in Hindi"})
            hindi[key] = ""
    out["hindi"] = hindi
    return out, log
