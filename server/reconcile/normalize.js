// Comparison keys only. Nothing here ever changes the text that is shown or stored.

const VOWELS = { अ: 'a', आ: 'aa', इ: 'i', ई: 'ee', उ: 'u', ऊ: 'oo', ऋ: 'ri', ए: 'e', ऐ: 'ai', ओ: 'o', औ: 'au', ऑ: 'o', ऍ: 'e' };
const MATRAS = { 'ा': 'aa', 'ि': 'i', 'ी': 'ee', 'ु': 'u', 'ू': 'oo', 'ृ': 'ri', 'े': 'e', 'ै': 'ai', 'ो': 'o', 'ौ': 'au', 'ॉ': 'o', 'ॅ': 'e' };
const CONSONANTS = {
  क: 'k', ख: 'kh', ग: 'g', घ: 'gh', ङ: 'n', च: 'ch', छ: 'chh', ज: 'j', झ: 'jh', ञ: 'n',
  ट: 't', ठ: 'th', ड: 'd', ढ: 'dh', ण: 'n', त: 't', थ: 'th', द: 'd', ध: 'dh', न: 'n',
  प: 'p', फ: 'ph', ब: 'b', भ: 'bh', म: 'm', य: 'y', र: 'r', ल: 'l', व: 'v',
  श: 'sh', ष: 'sh', स: 's', ह: 'h',
};
const VIRAMA = '्';
const NUKTA = '़';

// English words that a model may write in Devanagari, and common Hindi spellings.
const LEXICON = {
  आई: 'i', एम: 'am', इज़: 'is', इज: 'is', माय: 'my', नेम: 'name', लिव: 'live', इन: 'in', एंड: 'and',
  लाइक: 'like', सो: 'so', एक्चुअली: 'actually', बुक्स: 'books', रीडिंग: 'reading', फ्रॉम: 'from',
  अम: 'um', उम: 'um', उम्म: 'um', अं: 'um', अह: 'uh',
  मैं: 'main', में: 'me', है: 'hai', हैं: 'hain', हूँ: 'hun', हूं: 'hun', नहीं: 'nahi', और: 'aur', यह: 'yeh', वह: 'voh',
};
const SPELLINGS = { mein: 'me', hoon: 'hun', hu: 'hun', nahin: 'nahi', nai: 'nahi', wo: 'voh', woh: 'voh', ye: 'yeh' };
const FILLERS = new Set(['um', 'umm', 'ummm', 'uh', 'uhh', 'uhm', 'erm', 'er', 'hmm', 'hmmm', 'mm', 'ah', 'aah']);

export const hasDevanagari = (text) => /[\u0900-\u097F]/.test(text);

export const stripPunctuation = (word) =>
  word.normalize('NFC').replace(/^[^\p{L}\p{M}\p{N}]+|[^\p{L}\p{M}\p{N}]+$/gu, '');

export function transliterate(word) {
  const chars = [...word.normalize('NFD').replaceAll(NUKTA, '')];
  const units = []; // { text, inherent } per letter
  chars.forEach((c, i) => {
    if (CONSONANTS[c]) {
      const next = chars[i + 1];
      // The unwritten "a" is silent at the end of a word.
      units.push({ text: CONSONANTS[c], inherent: Boolean(next && !MATRAS[next] && next !== VIRAMA) });
    } else if (VOWELS[c]) units.push({ text: VOWELS[c], vowel: true });
    else if (MATRAS[c] && units.length) Object.assign(units.at(-1), { text: units.at(-1).text + MATRAS[c], vowel: true, matra: true });
    else if (c === 'ं' || c === 'ँ') units.push({ text: 'n' });
    else if (c !== VIRAMA) units.push({ text: c });
  });
  // It is also usually silent mid-word before a vowelled consonant: खेलना is "khelna".
  units.forEach((unit, i) => {
    const before = units[i - 1];
    if (unit.inherent && before && (before.vowel || before.inherent) && units[i + 1]?.matra) unit.inherent = false;
  });
  return units.map((u) => u.text + (u.inherent ? 'a' : '')).join('');
}

/** Spelling-insensitive form of a Romanised Hindi word. */
const fold = (w) => w.replace(/chchh/g, 'chh').replace(/aa+/g, 'a').replace(/ee/g, 'i').replace(/oo/g, 'u').replace(/w/g, 'v').replace(/ph/g, 'f');

/** { key, sound, script, filler } for one word. */
export function describe(word) {
  const bare = stripPunctuation(word).toLowerCase();
  const script = hasDevanagari(bare) ? 'devanagari' : 'latin';
  let key = LEXICON[bare.normalize('NFC')] ?? (script === 'devanagari' ? transliterate(bare) : bare.replace(/[’']/g, "'"));
  key = SPELLINGS[key] ?? key;
  const filler = FILLERS.has(key);
  if (filler) key = key.replace(/(.)\1+/g, '$1'); // umm and um are the same sound
  return { key, sound: fold(key), script, filler };
}

/**
 * Whether two described words are the same spoken word. Loose sound matching is
 * only for Romanised Hindi against Devanagari, never English against English.
 */
export function sameWord(a, b) {
  if (a.key === b.key) return true;
  return a.script !== b.script && !a.filler && !b.filler && a.sound === b.sound;
}

export const tokenize = (text = '') => text.split(/\s+/).filter((w) => stripPunctuation(w));
