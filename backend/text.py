"""Word comparison keys and script detection. Nothing here changes stored text."""
import re
import unicodedata

VOWELS = dict(zip("अआइईउऊऋएऐओऔऑऍ", "a aa i ee u oo ri e ai o au o e".split()))
MATRAS = dict(zip("ािीुूृेैोौॉॅ", "aa i ee u oo ri e ai o au o e".split()))
CONSONANTS = dict(zip(
    "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
    "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h".split(),
))
VIRAMA, NUKTA = "\u094d", "\u093c"
# English words a model may write in Devanagari, and common Hindi spellings.
LEXICON = {
    "आई": "i", "एम": "am", "इज़": "is", "इज": "is", "माय": "my", "नेम": "name", "लिव": "live", "इन": "in",
    "एंड": "and", "लाइक": "like", "सो": "so", "एक्चुअली": "actually", "बुक्स": "books", "रीडिंग": "reading",
    "फ्रॉम": "from", "अम": "um", "उम": "um", "उम्म": "um", "अं": "um", "अह": "uh",
    "मैं": "main", "में": "me", "है": "hai", "हैं": "hain", "हूँ": "hun", "हूं": "hun", "नहीं": "nahi",
    "और": "aur", "यह": "yeh", "वह": "voh",
}
LEXICON = {unicodedata.normalize("NFC", k): v for k, v in LEXICON.items()}
ENGLISH_IN_DEVANAGARI = {"i", "am", "is", "my", "name", "live", "in", "and", "like", "so", "actually", "books", "reading", "from"}
SPELLINGS = {"mein": "me", "hoon": "hun", "hu": "hun", "nahin": "nahi", "nai": "nahi", "wo": "voh", "woh": "voh", "ye": "yeh"}
FILLERS = {"um", "umm", "ummm", "uh", "uhh", "uhm", "erm", "er", "hmm", "hmmm", "mm", "ah", "aah", "hamm", "hm"}
# Hesitation sounds Sarvam writes in Devanagari. "आ" is also a word ("come"), so these count as fillers
# only when they stand alone, ending in punctuation (Sarvam writes "अं। आ।").
DEVANAGARI_SOUNDS = {"आ", "आं", "एं", "ऊं", "अम्", "अम", "ओ", "ह्म"}


def has_devanagari(text):
    return bool(re.search("[\u0900-\u097f]", text))


def strip_punctuation(word):
    chars = unicodedata.normalize("NFC", word)
    keep = lambda c: unicodedata.category(c)[0] in "LMN"
    start, end = 0, len(chars)
    while start < end and not keep(chars[start]):
        start += 1
    while end > start and not keep(chars[end - 1]):
        end -= 1
    return chars[start:end]


def transliterate(word):
    chars = unicodedata.normalize("NFD", word).replace(NUKTA, "")
    units = []
    for i, c in enumerate(chars):
        if c in CONSONANTS:
            nxt = chars[i + 1] if i + 1 < len(chars) else ""
            units.append({"t": CONSONANTS[c], "inherent": bool(nxt and nxt not in MATRAS and nxt != VIRAMA)})
        elif c in VOWELS:
            units.append({"t": VOWELS[c], "vowel": True})
        elif c in MATRAS and units:
            units[-1].update(t=units[-1]["t"] + MATRAS[c], vowel=True, matra=True)
        elif c in "\u0902\u0901":
            units.append({"t": "n"})
        elif c != VIRAMA:
            units.append({"t": c})
    # The unwritten "a" is also silent mid-word before a vowelled consonant.
    for i, unit in enumerate(units):
        if (unit.get("inherent") and i > 0 and i + 1 < len(units) and units[i + 1].get("matra")
                and (units[i - 1].get("vowel") or units[i - 1].get("inherent"))):
            unit["inherent"] = False
    return "".join(u["t"] + ("a" if u.get("inherent") else "") for u in units)


def _fold(word):
    word = re.sub("aa+", "a", word.replace("chchh", "chh"))
    return word.replace("ee", "i").replace("oo", "u").replace("w", "v").replace("ph", "f")


def describe(word):
    bare = strip_punctuation(word).lower()
    script = "devanagari" if has_devanagari(bare) else "latin"
    key = LEXICON.get(bare) or (transliterate(bare) if script == "devanagari" else bare.replace("’", "'"))
    key = SPELLINGS.get(key, key)
    filler = key in FILLERS or (script == "devanagari" and bare in DEVANAGARI_SOUNDS
                                 and bool(re.search(r"[।.,!?…]$", word.strip())))
    if filler:
        key = re.sub(r"(.)\1+", r"\1", key)
    return {"key": key, "sound": _fold(key), "script": script, "filler": filler}


def same_word(a, b):
    if a["key"] == b["key"]:
        return True
    return a["script"] != b["script"] and not a["filler"] and not b["filler"] and a["sound"] == b["sound"]


def tokenize(text):
    return [w for w in (text or "").split() if strip_punctuation(w)]
