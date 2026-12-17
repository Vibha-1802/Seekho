"""The one token list every module reads. Built from the reconciled transcript."""
from ..text import ENGLISH_IN_DEVANAGARI, describe, strip_punctuation, tokenize
from ..transcription.reconcile import align


def initial_language(info):
    if info["filler"]:
        return "filler"
    if info["key"].isdigit():
        return "shared"
    if info["script"] == "devanagari":
        return "english" if info["key"] in ENGLISH_IN_DEVANAGARI else "hindi"
    return "unknown"  # Latin words need context; no dictionary guessing


def _token(text, start=None, end=None, uncertain=False):
    info = describe(text)
    return {"text": text, "key": info["key"], "script": info["script"], "start_ms": start, "end_ms": end,
            "uncertain": uncertain, "filler": info["filler"], "lang": initial_language(info), "pos": "other"}


def build(transcription, answers=None, confirmed=None):
    """Returns (tokens, disputed_fillers, confirmed_text or None).

    answers: {aligned token index: chosen text} from the learner's replies.
    """
    answers = {int(k): v for k, v in (answers or {}).items()}
    tokens, disputed = [], 0
    for t in transcription["aligned_tokens"]:
        index = t["index"]
        text = answers.get(index, t["selected"])
        unsure = t["uncertain"] and index not in answers
        sides = [describe(w) for w in (t.get("sarvam"), t.get("whisper")) if w]
        if unsure and any(s["filler"] for s in sides):
            disputed += 1
        for word in tokenize(text):
            tokens.append(_token(word, t["startMs"], t["endMs"], unsure))
    if confirmed is None and answers:
        confirmed = " ".join(t["text"] for t in tokens)
    elif confirmed is not None:
        base = [{**describe(t["text"]), "startMs": t["start_ms"], "endMs": t["end_ms"], "ref": t} for t in tokens]
        new = [{**describe(w), "startMs": None, "endMs": None, "word": w} for w in tokenize(confirmed)]
        tokens = [_token(b["word"], a["startMs"] if a else None, a["endMs"] if a else None)
                  for a, b in align(base, new) if b]
        disputed = 0
    for i, t in enumerate(tokens):
        t["i"] = i
    return tokens, disputed, confirmed


def find(tokens, quote):
    """Token indexes (first, last) of a quoted phrase, or None."""
    wanted = [describe(w)["key"] for w in tokenize(quote)]
    keys = [t["key"] for t in tokens]
    for start in range(len(keys) - len(wanted) + 1):
        if wanted and keys[start:start + len(wanted)] == wanted:
            return start, start + len(wanted) - 1
    return None


def span_info(tokens, quote):
    found = find(tokens, quote)
    if not found:
        return {"token_span": None, "start_ms": None, "end_ms": None, "uncertain": True}
    part = tokens[found[0]:found[1] + 1]
    return {"token_span": list(found),
            "start_ms": next((t["start_ms"] for t in part if t["start_ms"] is not None), None),
            "end_ms": next((t["end_ms"] for t in reversed(part) if t["end_ms"] is not None), None),
            "uncertain": any(t["uncertain"] for t in part)}


def lexical(tokens):
    return [t for t in tokens if not t["filler"] and strip_punctuation(t["text"])]


CONTEXT_FILLERS = {"like", "actually", "basically", "matlab", "know"}
LIKE_AS_VERB = {"i", "we", "you", "they", "he", "she", "would", "really", "also", "don't", "do", "dont", "not", "to",
                "mujhe", "मुझे"}


def mark_context_fillers(tokens, events):
    """Words the LLM quoted as fillers in context ("like", "actually", "basically", "you know", "matlab").
    Each must be found in the transcript; "like" after a subject or "to" is a verb and never counts."""
    marked = []
    for e in events:
        if e["type"] != "filler":
            continue
        span = find(tokens, e["quote"])
        if not span:
            continue
        for i in range(span[0], span[1] + 1):
            t = tokens[i]
            if t["filler"] or t["key"] not in CONTEXT_FILLERS:
                continue
            before = tokens[i - 1]["key"] if i else None
            if t["key"] == "know":
                if before != "you":
                    continue
                pair = [tokens[i - 1], t]
            elif t["key"] == "like" and before in LIKE_AS_VERB:
                continue
            else:
                pair = [t]
            for p in pair:
                p["filler"], p["lang"] = True, "filler"
            marked.append(" ".join(p["text"] for p in pair))
    return marked
