"""Each card as ordered segments: {text, lang: "hi" | "en", role}. English targets are always "en",
so they are spoken in an English voice even inside a Hindi explanation."""
import re

from .guard import unsafe, unsafe_hindi

DEFAULT_HI = {
    "strength": "आपने हिम्मत से बोलकर अपनी बात बताई।",
    "why": "इसे ऐसे कहकर देखें:",
    "next_step": "एक बार और धीरे-धीरे बोलकर देखें।",
}


def seg(text, lang, role="explanation"):
    return {"text": text, "lang": lang, "role": role}


def practice_items(card, lang):
    out = [seg(card["intro"] if lang == "en" else card["intro_hi"], lang)]
    for item in card["items"]:
        if "options" in item:  # another word that fits: say the sentence with it
            other = item["options"][1] if len(item["options"]) > 1 else item["word"]
            out.append(seg(re.sub(rf"\b{re.escape(item['word'])}\b", other, item["sentence"], count=1, flags=re.I), "en", "target"))
        elif "hindi" in item:
            out += [seg(item["hindi"], "hi", "original"), seg(item["say"], "en", "target")]
        elif "then" in item:
            out += [seg(item["say"], "en", "target"), seg("(breath)" if lang == "en" else "(साँस)", lang, "pause"),
                    seg(item["then"], "en", "target")]
        else:
            out.append(seg(item["say"].replace("___", "…"), "en", "target"))
    return out


def build(cards):
    """{"en": {card: [segments]}, "hi": {...}}."""
    hindi = cards.get("hindi") or {}
    fix, bridge, upgraded, practice, progress = (cards.get(k) for k in ("try_this", "bridge", "upgraded", "practice", "progress"))
    out = {}
    for lang in ("en", "hi"):
        c = {}
        c["strength"] = [seg(cards["strength"], "en")] if lang == "en" else [seg(hindi.get("strength") or DEFAULT_HI["strength"], "hi")]
        if bridge:
            c["bridge"] = [seg("You said:" if lang == "en" else "आपने कहा:", lang), seg(bridge["hindi"], "hi", "original"),
                           seg("In English:" if lang == "en" else "अंग्रेज़ी में:", lang), seg(bridge["english"], "en", "target")]
        if fix:
            if lang == "en":
                c["try_this"] = [seg("Try saying:", "en"), seg(fix["suggested"], "en", "target")] + ([seg(fix["why"], "en")] if fix.get("why") else [])
            else:
                c["try_this"] = [seg(hindi.get("why") or DEFAULT_HI["why"], "hi"), seg(fix["suggested"], "en", "target")]
        if upgraded:
            c["upgraded"] = [seg(upgraded, "en", "target")] if lang == "en" else [
                seg("आपका जवाब, अंग्रेज़ी में ऐसे:", "hi"), seg(upgraded, "en", "target")]
        if practice:
            c["practice"] = practice_items(practice, lang)
        else:
            text = cards["next_step"] if lang == "en" else (hindi.get("next_step") or DEFAULT_HI["next_step"])
            c["practice"] = [seg(text, lang)]
        if progress:
            lines = progress["wins"] or progress["effort"]
            if progress.get("baseline"):
                c["progress"] = [seg(progress["message"] if lang == "en" else progress["message_hi"], lang)]
            else:
                c["progress"] = [s for w in lines for s in ([seg(w["text"], "en")] if lang == "en" else w["hi"])]
                if progress.get("bigger_sentences"):
                    c["progress"].append(seg("You tried bigger sentences this time. That is how English grows." if lang == "en"
                                             else "इस बार आपने बड़े वाक्य बोलने की कोशिश की। अंग्रेज़ी ऐसे ही बढ़ती है।", lang))
        out[lang] = c
    return out


def check(segments, cards, transcript=""):
    """Problems, for the guard log. Every corrected phrase must be an English target in both languages."""
    problems = []
    fix = cards.get("try_this")
    for lang, by_card in segments.items():
        for card, items in by_card.items():
            for s in items:
                if s["lang"] not in ("en", "hi"):
                    problems.append(f"{lang}.{card}: unknown language {s['lang']}")
                if s["lang"] == "hi" and unsafe_hindi(s["text"]):
                    problems.append(f"{lang}.{card}: banned Hindi word")
                if s["lang"] == "en" and s["role"] != "original" and unsafe(s["text"], transcript):
                    problems.append(f"{lang}.{card}: banned English word")
        if fix and not any(s["lang"] == "en" and s["role"] == "target" and s["text"] == fix["suggested"]
                           for s in by_card.get("try_this", [])):
            problems.append(f"{lang}.try_this: corrected phrase is not an English target")
        if cards.get("upgraded") and not any(s["lang"] == "en" and s["role"] == "target" for s in by_card.get("upgraded", [])):
            problems.append(f"{lang}.upgraded: answer is not an English target")
    return problems
