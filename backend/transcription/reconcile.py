"""Alignment, disagreement labels, word decisions and agreement statistics.

Port of the Node version. Thresholds are untuned heuristics.
"""
import re

from ..text import describe, same_word, tokenize

GAP, NEAR_MS = 1, 600
DEFAULTS = {"strong": 0.85, "weak": 0.35, "clear_votes": 2, "time_gap_ms": 300}
GRAMMAR_WORDS = set("am is are was were a an the to of in on at did do does have has".split())


def _cost(a, b):
    timed = a["startMs"] is not None and b["startMs"] is not None
    apart = abs((a["startMs"] + a["endMs"]) - (b["startMs"] + b["endMs"])) / 2 if timed else 0
    penalty = min(1, apart / 3000) if timed and apart > NEAR_MS else 0
    if same_word(a, b):
        return penalty
    alike = a["key"][:1] == b["key"][:1] or a["key"][-1:] == b["key"][-1:]
    return 1.5 - (0.2 if alike else 0) - (0.1 if timed and apart < 250 else 0) + penalty


def align(first, second):
    """Needleman-Wunsch. Returns [(a, b)]; None where only one side has a word."""
    table = [[0.0] * (len(second) + 1) for _ in range(len(first) + 1)]
    for i in range(1, len(first) + 1):
        table[i][0] = i * GAP
    for j in range(1, len(second) + 1):
        table[0][j] = j * GAP
    for i in range(1, len(first) + 1):
        for j in range(1, len(second) + 1):
            table[i][j] = min(table[i - 1][j - 1] + _cost(first[i - 1], second[j - 1]),
                              table[i - 1][j] + GAP, table[i][j - 1] + GAP)
    pairs, i, j = [], len(first), len(second)
    while i or j:
        if i and j and abs(table[i][j] - table[i - 1][j - 1] - _cost(first[i - 1], second[j - 1])) < 1e-9:
            i, j = i - 1, j - 1
            pairs.append((first[i], second[j]))
        elif i and abs(table[i][j] - table[i - 1][j] - GAP) < 1e-9:
            i -= 1
            pairs.append((first[i], None))
        else:
            j -= 1
            pairs.append((None, second[j]))
    return pairs[::-1]


def distance(a, b, same=lambda x, y: x == y):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        nxt = [i]
        for j, y in enumerate(b, 1):
            nxt.append(min(row[j] + 1, nxt[j - 1] + 1, row[j - 1] + (0 if same(x, y) else 1)))
        row = nxt
    return row[-1]


def to_tokens(result):
    if not result:
        return []
    words = result.get("words") or [{"word": w} for w in tokenize(result.get("text"))]
    return [{"text": w["word"].strip(), "startMs": w.get("startMs"), "endMs": w.get("endMs"),
             "probability": w.get("probability"), **describe(w["word"])}
            for w in words if tokenize(w["word"])]


def _agreed(pair):
    a, b = pair
    return bool(a and b and same_word(a, b))


def classify(pairs, index, t=DEFAULTS):
    a, b = pairs[index]
    types = []
    if a and b:
        if not same_word(a, b):
            types.append("substitution")
            if a["script"] != b["script"]:
                types.append("language")
        elif a["script"] != b["script"]:
            types.append("script")
        if a["startMs"] is not None and b["startMs"] is not None and abs(a["startMs"] - b["startMs"]) > t["time_gap_ms"]:
            types.append("timestamp")
    else:
        only = a or b
        types.append("deletion" if a else "insertion")
        near = [w for p in pairs[max(0, index - 1):index] + pairs[index + 1:index + 2] for w in p if w]
        if any(same_word(n, only) for n in near):
            types.append("repetition")
        if only["key"] in GRAMMAR_WORDS:
            types.append("possible_grammar_normalisation")
    if ((a and a["filler"]) or (b and b["filler"])) and not (a and b and same_word(a, b)):
        types.append("filler")
    return types


def disputed_spans(pairs, total_ms, pad_ms=1000):
    spans = []
    for index, pair in enumerate(pairs):
        if _agreed(pair):
            continue
        if spans and index - spans[-1]["indexes"][-1] <= 2:
            spans[-1]["indexes"].append(index)
        else:
            spans.append({"indexes": [index]})
    for span in spans:
        around = [w for p in pairs[max(0, span["indexes"][0] - 1):span["indexes"][-1] + 2]
                  for w in p if w and w["startMs"] is not None]
        span["startMs"] = max(0, min(w["startMs"] for w in around) - pad_ms) if around else None
        span["endMs"] = min(total_ms, max(w["endMs"] for w in around) + pad_ms) if around else None
        span["weight"] = 2 if any(pairs[i][0] and pairs[i][1] for i in span["indexes"]) else 1
    return spans


def clip_supports(tokens, candidate, before, after):
    """True / False, or None when the surrounding words are not in the clip."""
    def at(word, begin=0):
        if not word:
            return -1
        return next((i for i in range(begin, len(tokens)) if same_word(tokens[i], word)), -1)
    left = at(before)
    right = at(after, left + 1)
    if left < 0 and right < 0:
        return None
    start = left + 1 if left >= 0 else max(0, right - 2)
    end = right if right >= 0 else min(len(tokens), start + 2)
    return any(same_word(w, candidate) for w in tokens[start:end])


def _decide(a, b, clips, before, after, sound_at, t):
    def sound(w):
        if w["startMs"] is None:
            return None
        return sound_at(w["startMs"] - 150, w["endMs"] + 150)

    def votes(word):
        return [clip_supports(c, word, before, after) for c in clips]

    def out(selected, source, status, reason, options=None):
        return {"selected": selected, "source": source, "status": status, "reason": reason,
                **({"options": options} if options else {})}

    if a and b and same_word(a, b):
        if b["probability"] is not None and b["probability"] < t["weak"] and sound(b) is False:
            return out(a["text"], "both", "uncertain", "Both agree, but Whisper is unsure and the audio is silent", [a["text"]])
        return out(a["text"], "both", "agreed", "Both engines heard the same word")
    strong = lambda w: (w["probability"] or 0) >= t["strong"]
    if a and b:
        for_a = 1 + votes(a).count(True)
        for_b = 1 + votes(b).count(True)
        if abs(for_a - for_b) >= t["clear_votes"]:
            winner = a if for_a > for_b else b
            return out(winner["text"], "sarvam" if for_a > for_b else "whisper", "resolved",
                       f"Clip re-check: {max(for_a, for_b)} transcripts against {min(for_a, for_b)}")
        if not a["filler"] and not b["filler"] and strong(b) and for_b >= for_a:
            return out(b["text"], "whisper", "resolved", f"Whisper word probability {b['probability']}")
        prefer_b = for_b > for_a or (for_b == for_a and strong(b))
        return out((b if prefer_b else a)["text"], "whisper" if prefer_b else "sarvam", "uncertain",
                   "Not enough evidence to choose", [a["text"], b["text"]])
    only, source = (a, "sarvam") if a else (b, "whisper")
    found = votes(only)
    yes, no = found.count(True), found.count(False)
    if sound(only) is False:
        return out("", None, "rejected", "No sound at the time claimed for this word")
    if yes > no and yes > 0:
        return out(only["text"], source, "recovered", f"Clip re-check found it ({yes} of {len(found)})")
    if no >= 2 and yes == 0:
        return out("", None, "rejected", "Neither engine heard it again in the clip")
    if not only["filler"] and strong(only) and no == 0:
        return out(only["text"], source, "recovered", f"Whisper word probability {only['probability']}, with sound")
    return out("", None, "uncertain", "Only one engine heard it", [only["text"], ""])


def reconcile(sarvam, whisper, pairs, spans=(), clips=None, sound_at=lambda s, e: None, t=DEFAULTS):
    single = not sarvam or not whisper
    clips = clips or {}

    def nearest(index, step):
        i = index + step
        while 0 <= i < len(pairs):
            if _agreed(pairs[i]):
                return pairs[i][0]
            i += step
        return None

    tokens = []
    for index, (a, b) in enumerate(pairs):
        timed = b if b and b["startMs"] is not None else a
        span = next((n for n, s in enumerate(spans) if index in s["indexes"]), None)
        if single:
            only = a or b
            decision = {"selected": only["text"], "source": "sarvam" if a else "whisper", "status": "single_source",
                        "reason": "Only one engine was available, so this is not cross-checked"}
        else:
            decision = _decide(a, b, clips.get(span, []), nearest(index, -1), nearest(index, 1), sound_at, t)
        has_time = bool(timed) and timed["startMs"] is not None
        tokens.append({
            "index": index,
            "sarvam": a["text"] if a else None,
            "whisper": b["text"] if b else None,
            "startMs": timed["startMs"] if has_time else None,
            "endMs": timed["endMs"] if has_time else None,
            "timestampSource": ("whisper" if timed is b else "sarvam") if has_time else None,
            "agreement": "match" if _agreed((a, b)) else "unverified" if single else "mismatch",
            "types": [] if single else classify(pairs, index, t),
            "confidence": {"sarvam": None, "whisper": b["probability"] if b else None},
            "uncertain": decision["status"] == "uncertain",
            **decision,
        })
    # A word added from the other engine must not land after a full stop.
    kept = [x for x in tokens if x["selected"]]
    for current, following in zip(kept, kept[1:]):
        if following["sarvam"] is None:
            current["selected"] = re.sub(r"[.?!,।]+$", "", current["selected"])
    return tokens


def agreement_stats(a, b, aligned, span_count):
    longest = max(len(a), len(b))
    n = lambda test: sum(1 for t in aligned if test(t))
    return {
        "agreement": round(1 - distance(a, b, same_word) / longest, 4) if a and b else None,
        "matches": n(lambda t: t["agreement"] == "match"),
        "substitutions": n(lambda t: "substitution" in t["types"]),
        "insertions": n(lambda t: "insertion" in t["types"]),
        "deletions": n(lambda t: "deletion" in t["types"]),
        "disputedSegments": span_count,
        "recoveredWords": n(lambda t: t["selected"] and not t["sarvam"]),
        "unresolved": n(lambda t: t["uncertain"]),
    }
