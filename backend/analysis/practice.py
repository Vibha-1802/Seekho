"""One practice idea, chosen from the measurements, with material from her own answer.

Every candidate records the numbers that triggered it. Only one is shown (one area at a time);
the rest appear in the developer view. The LLM may supply material (alternatives, starters,
examples); code decides which practice, and falls back to templates.
"""
import re

from ..text import describe, tokenize
from .common import num

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")

TITLES = {
    "say_more": ("Ideas to say more", "और बताने के लिए कुछ विचार"),
    "pauses": ("Ideas for what to say next", "आगे क्या बोलें, इसके लिए विचार"),
    "sentence_building": ("Sentences you can build on", "ऐसे वाक्य जिन्हें आप बना सकती हैं"),
    "repetition": ("Fill the gap with a new word", "खाली जगह में नया शब्द भरें"),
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
    "repetition": ("You used one word a few times. Try a new word in the gap:",
                   "आपने एक शब्द कई बार बोला। खाली जगह में नया शब्द बोलकर देखें:"),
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
    repeated = {w: c for w, c in (vocab.get("repeated_lexical") or {}).items() if c >= settings["repeated_word_count"]}
    restarts = len(math.get("metrics", {}).get("false_starts", {}).get("immediate_restarts", []))
    if repeated:
        found["repetition"] = ", ".join(f"'{w}' × {c}" for w, c in sorted(repeated.items(), key=lambda x: -x[1]))
    elif restarts >= settings["immediate_restarts"]:
        found["repetition"] = f"{restarts} immediate restarts"
    hindi = value(m, "hindi_ratio")
    if hindi is not None and hindi >= settings["hindi_ratio_percent"]:
        found["hindi_phrases"] = f"Hindi words {num(hindi)}% ≥ {settings['hindi_ratio_percent']}%"
    fillers = value(m, "filler_frequency")
    if fillers is not None and fillers >= settings["filler_per_min"]:
        found["fillers"] = f"filler frequency {num(fillers)}/min ≥ {settings['filler_per_min']}"
    return found


def gap_items(vocab, material, upgraded, transcript, settings):
    """A sentence with her repeated word blanked, and other words that fit. Every option is acceptable."""
    repeated = sorted((vocab.get("repeated_lexical") or {}).items(), key=lambda x: -x[1])
    offered = {a["word"].lower(): [o for o in a["options"] if english(o)] for a in material.get("alternatives", [])}
    items = []
    for word, _ in repeated:
        options = offered.get(word) or settings["alternatives"].get(word)
        if not options:
            continue
        source = next((s for s in sentences_of(upgraded) + sentences_of(transcript)
                       if re.search(rf"\b{re.escape(word)}\b", s, re.I) and english(s)), None)
        if not source:
            continue
        gapped = re.sub(rf"\b{re.escape(word)}\b", "___", source, count=1, flags=re.I)
        items.append({"sentence": gapped, "options": [word, *options[:2]], "word": word})
        if len(items) == 2:
            break
    return items


def build(kind, material, vocab, thoughts, bridge, upgraded, transcript, settings):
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
    if kind == "repetition":
        return gap_items(vocab, material, upgraded, transcript, settings) or None
    if kind == "hindi_phrases":
        pairs = [{"hindi": t["original"], "say": t["meaning"]} for t in thoughts
                 if t.get("language") != "english" and DEVANAGARI.search(t["original"]) and english(t["meaning"])]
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
        items = build(kind, material, vocab, thoughts, cards.get("bridge"), cards.get("upgraded") or "", transcript, settings)
        tried.append({"kind": kind, "evidence": found.get(kind, "default"), "offered": bool(items)})
        if items:
            return {"kind": kind, "title": TITLES[kind][0], "title_hi": TITLES[kind][1], "intro": INTROS[kind][0],
                    "intro_hi": INTROS[kind][1], "items": items, "evidence": found.get(kind, "no issue crossed a threshold"),
                    "material_from": "llm" if material and kind != "polish" else "templates and her own answer"}, {"detected": found, "tried": tried}
    return None, {"detected": found, "tried": tried}
