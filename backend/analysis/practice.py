"""One practice idea, chosen from the measurements, with material from her own answer.

Every candidate records the numbers that triggered it. Only one is shown (one area at a time);
the rest appear in the developer view. The LLM may supply material (alternatives, starters,
examples); code decides which practice, and falls back to templates.
"""
import re

from ..text import describe, tokenize
from .common import num
from .speech_math import immediate_restarts

SMALL = {"the", "and", "a", "an", "is", "am", "are", "to", "in", "of", "my", "i", "me", "it", "for", "on", "at", "was",
         "with", "that", "this", "so", "but", "or", "be", "you", "your", "he", "she", "we", "they"}

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")

TITLES = {
    "say_more": ("Ideas to say more", "और बताने के लिए कुछ विचार"),
    "pauses": ("Ideas for what to say next", "आगे क्या बोलें, इसके लिए विचार"),
    "sentence_building": ("Sentences you can build on", "ऐसे वाक्य जिन्हें आप बना सकती हैं"),
    "stumbles": ("Say it once, smoothly", "एक बार में, आराम से बोलें"),
    "repetition": ("Another way to say it", "इसे कहने का एक और तरीका"),
    "hindi_phrases": ("Your ideas, in English", "आपके विचार, अंग्रेज़ी में"),
    "fillers": ("A quiet breath instead of 'umm'", "'umm' की जगह एक शांत साँस"),
    "polish": ("Say your answer once more", "अपना जवाब एक बार और बोलें"),
}
INTROS = {
    "say_more": ("You have more to share. Pick one and finish it out loud:",
                 "आपके पास बताने को और भी है। इनमें से एक चुनें और बोलकर पूरा करें:"),
    "pauses": ("When you stop to think, one of these can carry you to your next idea:",
               "जब आप सोचने के लिए रुकें, तो इनमें से कोई एक आपको अगले विचार तक ले जा सकता है:"),
    "sentence_building": ("Here is your own answer as short, complete sentences. Say each one:",
                          "यह आपका ही जवाब है, छोटे और पूरे वाक्यों में। हर वाक्य बोलकर देखें:"),
    "stumbles": ("While thinking, you said a word twice. That is normal. Here is the sentence said once:",
                 "सोचते समय आपने एक शब्द दो बार कहा। यह सामान्य है। यह रहा वाक्य, एक बार में:"),
    "repetition": ("You used one word in a few different sentences. That is fine. If you like, try another word that fits:",
                   "आपने एक शब्द कई अलग वाक्यों में बोला। यह ठीक है। चाहें तो कोई और सही शब्द आज़माएँ:"),
    "hindi_phrases": ("You said these in Hindi. Here they are in English:",
                      "आपने ये बातें हिंदी में कहीं। अंग्रेज़ी में ऐसे कह सकती हैं:"),
    "fillers": ("When you need a moment, take a quiet breath, then go on. Try it here:",
                "जब आपको सोचने का समय चाहिए, तो एक शांत साँस लें और फिर बोलें। यहाँ आज़माएँ:"),
    "polish": ("Say your upgraded answer once more, slowly.",
               "अपना नया जवाब एक बार और धीरे-धीरे बोलें।"),
}


def english(text):
    return bool(text) and not DEVANAGARI.search(text)


def value(metrics, name):
    return (metrics.get(name) or {}).get("value")


def sentences_of(text):
    return [s.strip() for s in SENTENCE_END.split(text or "") if s.strip()]


def detect(math, mix, vocab, behaviour, events, sentences, tokens, settings):
    """Every issue whose numbers cross its threshold, with the numbers."""
    m, h = math.get("metrics", {}), mix.get("metrics", {})
    words = sum(1 for t in tokens if not t["filler"])
    speech_s = value(m, "speech_duration")
    found = {}
    if words and (words < settings["say_more_max_words"] or (speech_s is not None and speech_s < settings["say_more_max_speech_s"])):
        found["say_more"] = f"N = {words} words" + (f", S = {num(speech_s)} s of speech" if speech_s is not None else "")
    long_pauses = [p for p in math.get("pauses", []) if p["duration"] >= settings["long_pause_s"]]
    freq, lead = value(m, "pause_frequency"), value(m, "leading_silence")
    reasons = []
    if freq is not None and freq >= settings["pause_frequency_per_min"]:
        reasons.append(f"pause frequency {num(freq)}/min ≥ {settings['pause_frequency_per_min']}")
    if len(long_pauses) >= settings["long_pauses_count"]:
        reasons.append(f"{len(long_pauses)} pauses of {settings['long_pause_s']} s or more")
    if lead is not None and lead >= settings["long_initial_silence_s"]:
        reasons.append(f"{num(lead)} s before the first word")
    if reasons:
        found["pauses"] = "; ".join(reasons)
    done = h.get("completed_english_thoughts") or {}
    stops = sum(e["type"] in ("abandoned_sentence", "false_start") for e in events)
    if (done.get("value") is not None and done.get("denominator", 0) >= settings["min_attempted_sentences"]
            and done["value"] < settings["sentence_completion_below"]):
        found["sentence_building"] = f"completed English sentences {done['numerator']} ÷ {done['denominator']} = {num(done['value'])}"
    elif stops >= settings["abandoned_or_false_starts"]:
        found["sentence_building"] = f"{stops} sentences started and left"
    said_twice = immediate_restarts(tokens)
    if len(said_twice) >= settings["stumble_count"]:
        found["stumbles"] = "said twice in a row: " + ", ".join(f"'{w} {w}'" for w in said_twice)
    repeated = {w: c for w, c in spread_counts(tokens).items() if c >= settings["repeated_word_count"]}
    if repeated:
        found["repetition"] = "in separate places: " + ", ".join(
            f"'{w}' × {c}" for w, c in sorted(repeated.items(), key=lambda x: -x[1]))
    hindi = value(m, "hindi_ratio")
    if hindi is not None and hindi >= settings["hindi_ratio_percent"]:
        found["hindi_phrases"] = f"Hindi words {num(hindi)}% ≥ {settings['hindi_ratio_percent']}%"
    fillers = value(m, "filler_frequency")
    if fillers is not None and fillers >= settings["filler_per_min"]:
        found["fillers"] = f"filler frequency {num(fillers)}/min ≥ {settings['filler_per_min']}"
    return found


def spread_counts(tokens):
    """How often each content word appears, not counting a repeat said straight after itself
    ("I like like dancing" is one "like" said twice in a stumble, not two uses)."""
    counts, last = {}, None
    for t in tokens:
        if t["filler"]:
            continue
        key = t["key"]
        if key != last and t["script"] == "latin" and len(key) > 2 and key not in SMALL:
            counts[key] = counts.get(key, 0) + 1
        last = key
    return counts


def said_once(tokens):
    """Her words with fillers removed and a word or two-word phrase said twice in a row kept once."""
    kept = []
    for t in tokens:
        if t["filler"]:
            continue
        if kept and kept[-1]["key"] == t["key"]:
            continue
        kept.append(t)
    out, i = [], 0
    while i < len(kept):  # "I want I want" -> "I want"
        if i + 3 < len(kept) and [k["key"] for k in kept[i:i + 2]] == [k["key"] for k in kept[i + 2:i + 4]]:
            i += 2
            continue
        out.append(kept[i]["text"])
        i += 1
    return " ".join(out)


def stumble_items(tokens, upgraded):
    """The sentence said once: from the upgraded answer when it has the word, else her own words cleaned."""
    words = [w.split()[-1].lower() for w in immediate_restarts(tokens)]
    items = []
    for word in words:
        source = next((s for s in sentences_of(upgraded) if re.search(rf"\b{re.escape(word)}\b", s, re.I) and english(s)), None)
        if not source:
            own = [s for s in sentences_of(said_once(tokens)) if re.search(rf"\b{re.escape(word)}\b", s, re.I) and english(s)]
            source = own[0] if own else None
        if source and all(i["say"] != source for i in items):
            items.append({"say": source})
    return items[:2]


def variety_items(tokens, material, upgraded, settings):
    """A sentence from the upgraded answer with the often-used word marked, and other words that fit.
    Every option is fine; the learner's own word stays one of them."""
    repeated = sorted(spread_counts(tokens).items(), key=lambda x: -x[1])
    offered = {a["word"].lower(): [o for o in a["options"] if english(o)] for a in material.get("alternatives", [])}
    items = []
    for word, count in repeated:
        if count < settings["repeated_word_count"]:
            break
        options = offered.get(word) or settings["alternatives"].get(word)
        source = next((s for s in sentences_of(upgraded) if re.search(rf"\b{re.escape(word)}\b", s, re.I) and english(s)), None)
        if options and source:
            items.append({"sentence": source, "options": [word, *options[:2]], "word": word})
        if len(items) == 2:
            break
    return items


def build(kind, material, vocab, thoughts, bridge, upgraded, transcript, settings, tokens=()):
    """Items for one practice kind, or None when there is nothing real to offer."""
    if kind in ("say_more", "pauses"):
        given = [p for p in material.get("idea_prompts", []) if english(p) and "___" in p]
        covered = {t["topic"] for t in thoughts}
        templates = [s for topic, s in settings["starters"].items() if topic not in covered]
        prompts = (given + templates)[:3]
        return [{"say": p} for p in prompts] or None
    if kind == "sentence_building":
        examples = [s for s in material.get("example_sentences", []) if english(s)] or sentences_of(upgraded)
        return [{"say": s} for s in examples[:3]] or None
    if kind == "stumbles":
        return stumble_items(tokens, upgraded) or None
    if kind == "repetition":
        return variety_items(tokens, material, upgraded, settings) or None
    if kind == "hindi_phrases":
        from .guard import sayable
        pairs = [{"hindi": t["original"], "say": t["meaning"]} for t in thoughts
                 if t.get("language") != "english" and any(DEVANAGARI.search(w) and not describe(w)["filler"] for w in tokenize(t["original"]))
                 and english(t["meaning"]) and sayable(t["meaning"])]
        if bridge and not any(p["hindi"] == bridge["hindi"] for p in pairs):
            pairs.insert(0, {"hindi": bridge["hindi"], "say": bridge["english"]})
        return pairs[:3] or None
    if kind == "fillers":
        parts = sentences_of(upgraded)
        return [{"say": parts[0], "then": parts[1]}] if len(parts) >= 2 else None
    if kind == "polish":
        return [{"say": upgraded}] if upgraded else None
    return None


def choose(math, mix, vocab, behaviour, events, sentences, tokens, thoughts, llm, cards, transcript, settings):
    """The practice card and the full list of what was detected (for the developer view)."""
    material = (llm or {}).get("practice") or {}
    found = detect(math, mix, vocab, behaviour, events, sentences, tokens, settings)
    tried = []
    for kind in [k for k in settings["priority"] if k in found] + ["polish"]:
        items = build(kind, material, vocab, thoughts, cards.get("bridge"), cards.get("upgraded") or "", transcript, settings, tokens)
        tried.append({"kind": kind, "evidence": found.get(kind, "default"), "offered": bool(items)})
        if items:
            return {"kind": kind, "title": TITLES[kind][0], "title_hi": TITLES[kind][1], "intro": INTROS[kind][0],
                    "intro_hi": INTROS[kind][1], "items": items, "evidence": found.get(kind, "no issue crossed a threshold"),
                    "material_from": "llm" if material and kind != "polish" else "templates and her own answer"}, {"detected": found, "tried": tried}
    return None, {"detected": found, "tried": tried}
