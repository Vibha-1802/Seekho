# Didi: a judgment-free English speaking coach

The character system for Seekho's speaking coach: five coaches, three tones,
four avatar expressions, read-aloud preview and a chat preview. Sample lines are mock
data.

Phase 2 adds a 30-second answer to "Tell me about yourself", two-engine
transcription, feedback cards and an internal learner support profile. There is
no login and no teaching engine.

## Setup

You need Node.js 20.19 or newer (22.12 or newer on the 22 line).

    npm install
    npm run dev       # open the address it prints (recording also needs the backend, below)
    npm test          # checks the feedback and safety rules
    npm run build     # production files in dist/
    npm run preview   # serve the production build

To try it on a phone on the same Wi-Fi: `npm run dev -- --host`.

## Character voices (Sarvam AI)

Voices are generated once with Sarvam's Bulbul model and played from
`public/audio/`. The character clips need no key to play. Recording and feedback use the Python
backend described below, which calls Sarvam.

1. Create a key in the Sarvam dashboard.
2. Copy `.env.example` to `.env` (next to `package.json`) and set
   `SARVAM_API_KEY=your_key`. Git ignores `.env`.
3. `npm run audio:estimate` shows the files, characters and cost. No API calls.
4. `npm run audio:audition` makes five clips in `auditions/`. Listen to them.
5. When happy, `npm run audio:generate -- --approved` makes the library: an
   introduction and a feedback clip per coach, in the Gentle tone (10 clips).
   Only these two lines have audio. The greeting plays in any tone. In
   Playful and Energetic the feedback message shows as text, with a note that voice is available in Gentle. To generate more, add to
   `library` in `src/data/voices.json`.
6. Commit `public/audio/` and `src/data/audioManifest.json`.

| Coach | v3 speaker | How Sarvam describes it | v4 Flash persona to compare |
| --- | --- | --- | --- |
| Didi | ishita | polished, articulate | ishita_enhi_companion |
| Bhaiya | ratan | rich, mature | ratan_hi_latenight_warm (Hindi persona) |
| Pari | simran | rich, mature | simran_enhi_companion |
| Student Buddy | aditya | modern, crisp | aditya_hi_conversational |
| Bruno | shubh | confident, bold | shubh_enhi_ads |

Settings are in `src/data/voices.json`:

- `speaker`, `paceScale`, `audioDir` per coach; `pace` and `temperature` per
  tone. Only pace and temperature are sent (pitch and loudness are left out,
  because Sarvam's pages disagree on whether v3 supports them).
- `speech` maps each Romanised Hindi phrase to Devanagari. The screen keeps the
  Romanised text. Add an entry when you add a Hindi phrase.

Existing files are never regenerated on their own. After changing text or a
voice, the script lists what is out of date; add `--force` (and, to limit cost,
`--character=pari`) to replace them. If on-screen text no longer matches a
clip, that line has no audio until you regenerate it.

To compare the newer model on the audition lines only:
`npm run audio:audition -- --model=bulbul:v4-flash`. Using v4 for the whole
library means setting `model` and each `speaker` in `voices.json` to v4 values.

Sources: [models](https://docs.sarvam.ai/api/getting-started/models/bulbul),
[voices](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/voices),
[REST API](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/rest-api),
[pricing](https://docs.sarvam.ai/api/getting-started/pricing)
(checked 17 December 2026).

## Running the app (Python backend)

One FastAPI service holds the keys, transcribes, analyses and serves the built app.

### Set up once (Anaconda Prompt, in the project folder)

    conda create -n didi python=3.11 -y
    conda activate didi
    pip install -r backend/requirements.txt
    pip install -r backend/requirements-optional.txt   # optional: compares meaning across attempts

The first run downloads the Whisper model (about 0.5 GB). FFmpeg is only needed
for audio that is not the app's own 16 kHz WAV.

### Run (two windows)

    conda activate didi && npm run server     # http://127.0.0.1:8787
    npm run dev

Add `?debug=1` to the address for the dashboard. On an Android phone, use USB port
forwarding in `chrome://inspect` (the microphone needs localhost or https).

### Node server (fallback)

`npm run server:node` (plus `npm run whisper`) still does recording and
transcription, without feedback. Compare the two on a real recording before
deleting it:

    npm run server:node
    python -m uvicorn backend.app:app --port 8788
    python -m backend.parity recording.wav

This comparison has not been run yet.

## Architecture and data flow

    record (browser) -> /stream (live words) 
                     -> /reconcile: Sarvam REST + faster-whisper -> compare -> one transcript
    Get my feedback  -> /api/analyse (recording ID, no re-upload)
        Silero VAD ----\
        spaCy, n-grams -> one LLM call -> guard -> modules 1-5 -> patterns -> progression
        -> cards (learner) and support profile (dashboard only); saved to SQLite

| Path | Holds |
| --- | --- |
| `backend/app.py` | Routes: `/health`, `/transcribe`, `/stream`, `/reconcile`, `/api/analyse`, `/api/attempts/{id}`, `/api/progression/{learner_id}`, `/api/interaction-events`, `/api/tts` |
| `backend/transcription/` | Both engines and reconciliation |
| `backend/analysis/` | Modules 1 to 6, guard, pattern recognition, cards |
| `backend/llm/` | Providers, prompt, response schema |
| `backend/config/` | All thresholds, bounds and weights |
| `server/`, `whisper_service/` | Node fallback and its Whisper service (`engine.py` is shared) |
| `eval/`, `CHECKLIST.md` | Evaluation scripts and coverage |

Every module is timed and isolated: if one fails, `module_errors` says so and the
rest still run.

## Settings (`.env`)

| Variable | Default | Use |
| --- | --- | --- |
| `SARVAM_API_KEY` | none | Transcription, feedback model, voices |
| `GEMINI_API_KEY` | none | Second feedback model |
| `SARVAM_LLM_MODEL`, `GEMINI_MODEL` | `sarvam-105b`, `gemini-3.8-flash` | |
| `GPTOSS_URL`, `GPTOSS_API_KEY`, `GPTOSS_MODEL` | none | Optional OpenAI-compatible host |
| `SARVAM_30B_MODEL` | none | Optional |
| `WHISPER_MODEL`, `WHISPER_DEVICE`, `WHISPER_COMPUTE`, `WHISPER_BEAM`, `WHISPER_LANGUAGE` | `small`, `cpu`, `int8`, 5, detect | Do not force `en` |
| `WHISPER_BACKEND`, `WHISPER_OFF` | `local` | `openai` is paid |
| `SARVAM_STT_LANGUAGE`, `SARVAM_FINAL_MODE` | `hi-IN`, `verbatim` | |
| `CROSS_CHECK` | off | `1` brings back the slow two-engine check (Sarvam verbatim + Whisper, re-checks and "Did you say…?" questions). Off: the live words are shown at once and one quick Sarvam codemix pass supplies word timings in the background |
| `RECONCILE_MAX_RETRIES` | 3 | Disputed clips re-checked (only with `CROSS_CHECK=1`) |
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-base` | |
| `DIDI_DB`, `PORT`, `HOST` | `data/didi.db`, 8787, 127.0.0.1 | |

## Formulas

Speech (T duration, S speech, Q = T - S, N words without fillers, E English,
H Hindi, U the rest, P internal pauses, F confirmed fillers, C switches):
speaking rate 60N/T; articulation rate 60N/S; occupancy 100S/T; non-speech
100Q/T; speech-to-silence S/Q; pause frequency 60P/T; pause mean, max and
population standard deviation; filler frequency 60F/T; 100E/N, 100H/N, 100U/N;
switching 60C/T; recording-onset latency = first speech time. A zero denominator
gives null. A switch is counted only between words labelled English and Hindi;
proper nouns, shared, ambiguous, unknown and filler words are skipped.

Agreement = 1 - edit distance / longer transcript length (not accuracy).

Normalisation: clip((x - lower) / (upper - lower), 0, 1); proportions stay in
[0, 1]. Hindi percentage is not an input to any index.

Observed proportions: A pauses before switch / switches with known timing; B, C
Hindi nouns or verbs / Hindi words; D self-corrections / (restarts and
corrections); E completed / attempted English sentences; F sentences with a
grammar pattern / sentences.

Beta-Binomial: posterior Beta(k + alpha, n - k + beta), mean (k + alpha) /
(n + alpha + beta), 95% credible interval. Prior Beta(1, 1). 4 of 5 gives 0.7143.
Speech events are correlated, so intervals are too narrow.

Index = sum(w x) / sum(w) over available features; coverage = available weight /
total weight; needs coverage >= 0.5 and 5 words.

Progression (each needs a real earlier attempt and a nonzero denominator):
grammar improvement = corrected / had a chance; independent correction =
corrected without hints / chances; hint dependency = exercises needing hints /
completed; vocabulary retention = reused / had a chance; knowledge transfer =
successes / new contexts; meaning preservation = retained / attempted again;
Hindi to English = Hindi thoughts now in English with meaning kept / attempted;
retry acceptance = accepted / offers with a decision.

## Thresholds, weights and priors

All are untested assumptions in `backend/config/`.

| File | Contents |
| --- | --- |
| `thresholds.json` | Pause 500 ms, long pause 2 s, long initial silence 4 s, very slow 60 wpm, switch run 3, restarts 3, apologies 2, similarity 0.8, prior Beta(1, 1), coverage 0.5, minimum words 5 |
| `normalisation.json` | Lower and upper bound per feature |
| `pattern_weights.json` | The six index weights from the brief |
| `llm_eval_weights.json` | Boundary 25, grammar 25, translation 20, meaning 15, JSON 10, latency 5 |
| `indian_english.json` | Phrases that are never "fixed" |

Four kinds of number, kept apart:
- **Measured statistics:** durations, pauses and counts.
- **Observed event proportions:** A to F.
- **Heuristic indices:** the six support values. Internal only.
- **Validated probabilities:** none exist.

## Libraries

| Library | Role |
| --- | --- |
| FastAPI, uvicorn, httpx, websockets, pydantic | Service, provider calls, validation |
| numpy, scipy | Audio samples, Beta intervals |
| silero-vad (torch) | Speech and pause detection |
| faster-whisper | Local second transcript |
| spaCy `en_core_web_sm` | Lemmas, agreement candidates, names check (English spans) |
| sentence-transformers (optional) | Cosine similarity A.B / (\|A\|\|B\|) |
| sqlite3 | Attempts and events |

Language labels come from the LLM in context. There is no dictionary classifier.

## Feedback model

`sarvam-105b` is tried first, then Gemini. That order follows the brief; **it is
not the result of a test.** To compare them, annotate transcripts as in
`eval/annotations.example.json`, save as `eval/annotations.json` and run
`python -m eval.llm_eval`. Published general benchmarks are not Hinglish tests.

| Provider | Grammar F1 | Boundary F1 | False corrections | JSON valid | Latency |
| --- | --- | --- | --- | --- | --- |
| Sarvam-105B | not run | | | | |
| Gemini Flash | not run | | | | |

## Progress, encouragement and Hindi explanations

**Comparison.** After each new attempt, `backend/analysis/compare.py` compares it with her previous attempt
and her first (from the third attempt on), using stored data only. No audio is analysed again. Each comparison
is saved in the `comparisons` table, linked to both attempt IDs. A measure is compared only when both
attempts have it; otherwise it is "skipped" with the reason, never zero.

Compared: speaking and articulation rate, recording-onset latency, pause frequency, mean and longest pause,
long pauses, filler frequency, English and Hindi word %, switching frequency, self-corrections, completed
English sentences, grammar concepts by ID (corrected, still present, new, no comparable chance), whether last
time's fix was used, new English words, and Hindi thoughts now said in English.

**How claims are made.** Wins are built in code from comparison fields, never by the language model:

| Win | Needs |
| --- | --- |
| Hindi thought now in English | LLM says the meaning was kept and no fact changed; the old thought had Devanagari; the new one is English and appears in her transcript; cosine similarity ≥ 0.8 when the embedding model is installed |
| Last fix used | the suggested words appear in her transcript, or the LLM concept check says she used it correctly |
| Grammar concept corrected | it was found before, she had a comparable chance now, and used it correctly |
| More complete English sentences | completed count rose |
| New words | 3 or more English content words she did not use last time (length sensitive) |
| Fewer long stops | fewer pauses of 2 s or more, while speaking at least 80% as long |
| Caught her own slip | more self-corrections, each quoted |

At most 3 are shown. If none apply, only true effort lines are shown (she tried again, how long she spoke,
she kept her own ideas). If grammar counts rose while she tried more English, the card says "You tried bigger
sentences". Faster speech, fewer pauses or less Hindi are never called better by themselves. The first
attempt shows a welcome message only. The six indices are never shown. The card wording is templates; the LLM
does not reword claims (so it cannot add any).

**Practice chosen from the numbers** (`backend/analysis/practice.py`, `config/practice.json`). One practice
card replaces the generic next step. The first issue in this order whose threshold is crossed is used:

| Issue | Trigger | Practice |
| --- | --- | --- |
| Short answer | under 15 words or 10 s of speech | sentence starters for topics she did not cover |
| Sentence building | under 60% of English sentences finished (2+), or 2+ left unfinished | her own answer as short complete sentences |
| Pauses | 8+ pauses a minute, 2+ pauses of 2 s, or 4 s before the first word | ideas for what to say next |
| Said twice in a row | a word or two said again straight away ("I like like dancing") | the sentence said once, from the upgraded answer, with Say it with me. Normal while thinking; nothing is swapped |
| Same word in separate sentences | a content word used 3+ times, not counting a repeat said straight after itself | the upgraded sentence with that word marked and other words that fit; her own word stays one of the options |
| Much Hindi | 40%+ Hindi words | her Hindi ideas with their English |
| Fillers | 6+ per minute | say a sentence, take a quiet breath, say the next |

**English | Hindi explanations.** Every card is stored as segments `{text, lang, role}` in both languages. Her
Hindi words are shown exactly as spoken. English target phrases (the fix, the upgraded answer, practice
sentences) are always `en` segments and are spoken with `language_code: en-IN`, even inside a Hindi
explanation; Hindi parts use `hi-IN`, same Bulbul speaker (per Sarvam's text-to-speech docs). Each segment is
voiced separately, cached on the server, and played in order with a short pause. If Sarvam fails, the phone's
voice is used for that segment in its own language, and the browser console says so. "Slow" slows only the
English targets. "Say it with me" records until she presses Stop (30 seconds at most), transcribes with Sarvam and shows what was heard,
with a gentle message. No scores. Banned words are checked in English and Hindi (गलत, ग़लती, बुरा, असफल …).
Not built: the optional Romanised line under Hindi text.

**Recordings (opt-in).** Off by default. "Keep my recordings on this device…" stores the audio in the
browser's own storage (IndexedDB) on that phone only; the server never stores audio. With it on, "Then vs now"
has a play button for each kept recording. "Delete my attempt" removes its audio, metrics and comparisons.
"Delete all my recordings" removes all kept audio and every attempt, event and comparison for her.

**Limit:** 30-second answers are noisy. A small change between two attempts may not be real progress.

## Games

After "Get my feedback" the page stays short: one strength, the progress card, and **one** game
invitation with a line about why it suits her ("Play" or "Maybe later"). "See my full answer" opens the
upgraded answer on its own screen. Games never appear inside the feedback page and never one after another.

**Choosing (code, `backend/analysis/games.py`, `backend/config/games.json`).** Evidence already computed for
the attempt is grouped by game. Uncertain evidence (words the engines were unsure of, or a slip she fixed
herself) is skipped. Up to 3 games are kept; the top one is offered now and the rest wait in the `games`
table. `rank = 3 × affects_communication + min(count, 3) + seen_before`.

| Game | Chosen when |
| --- | --- |
| Pause Architect | a pause of 2 s or more inside a full English sentence (3+ real words). The bridge shows that sentence and the next; logs go at the end of each sentence or idea, never inside one |
| Thinking Café | 3 or more fillers (transcript, words the LLM marked as fillers in context, or the verbatim pass) |
| Listening Camera | articulation rate ≥ 220 wpm (**untested threshold**) and an unfinished or restarted sentence |
| Language Backpack | a Hindi phrase of 2+ real Hindi words whose English is one clear sentence (3+ words) |
| Time Post Office | tense patterns |
| Family Group Chat | subject-verb agreement patterns |
| Lost and Found Desk | article or preposition patterns |
| Movie Director | sentence-structure or incomplete-sentence patterns, or unfinished sentences |

**Answers that cannot be followed get no game.** If the language model says the answer did not communicate or
was off-topic, or the answer has fewer than 4 words, or no sentence with 3 real English words (mostly one- or
two-word fragments), she sees a gentle "Let's try that once more" popup with starters, instead of a game.
"Record again" removes that attempt so it never becomes her first try; "See my feedback anyway" keeps it.

Level is beginner (Hindi hints shown) unless `independent_practice_readiness` is known and at least 0.6.

**When games appear.** Only one invitation is open at a time, for a learner. The next waiting game is
offered after her next recording or as "A game for you" on Meet your coach. After each recording the choice
is made again: a waiting game is dropped if she now says that part well, kept if there was no chance to use
it. The same game is not offered twice in a row when another one qualifies. "Maybe later" keeps it waiting
and it is not offered again in that browser tab's session. Waiting games survive a reload and are deleted with
the attempt they came from, and with "Delete all my recordings".

**Content.** `POST /api/games` builds content for the offered game only, from templates using her stored
words. One small, separate LLM call may add made-up situations or other people (all labelled made-up). The
guard rejects new names or places, banned words in English or Hindi, and English targets not in Latin
letters. If the call fails, the templates are used. The browser starts this as soon as feedback arrives.

**Playing.** Every game has the same four steps, one at a time: Notice (her words in the scene), Discover
(tap or choose), Understand (one short reason, English or Hindi, with Hear it), Say it (record until Stop).
Hint, Hear it, Try again and Skip are always there; after two tries she is offered "Let's move on". The end
screen lists what she can now say, then "Record my answer again" or "Done for now". No scores, lives, timers
or red marks.

**Checking a spoken round** (`POST /api/games/check`, WAV in memory only). The target is read from the server.
Grammar rounds use `contains()` on the corrected words, so "My father work in a bank" does not pass for
"father works". The pause game runs voice detection: long pauses must sit at the ends of ideas; short pauses
never count. Idea rounds need 60% of the content words. Open rounds use a short LLM check, with a phrase
check as fallback. If nothing was heard, the app says it did not catch that.

**Fillers.** "like", "actually", "basically", "you know" and "matlab" count only when the LLM quotes them as
fillers and the code agrees ("I like cooking" never counts). A background Sarvam verbatim pass (on by
default; `FILLER_PASS=0` turns it off) is used only as filler evidence. It costs one more speech-to-text call
per recording (about Rs 0.25 for 30 seconds) and never changes or delays the shown transcript.

Game rounds, hints and completions are stored apart from attempts, so they never enter the progress
comparison. `game_completed` is a different event from `exercise_completed`.

## Privacy and retention

| Service | Receives |
| --- | --- |
| Sarvam | Recording (speech-to-text) and "Say it with me" clips; transcript, language evidence and earlier-attempt summaries (feedback model); card text for voice (text-to-speech) |
| Gemini (only with a key) | The same text, never audio. Also used when the Sarvam model fails. Check its free-tier data terms |
| GPT-OSS host (only if set) | The same text |
| Whisper, VAD, spaCy, embeddings | Run on your laptop |

Audio stays in memory for up to 30 minutes and is never written to disk.
Transcripts, features and feedback are stored in `data/didi.db` **until deleted**
("Delete my attempt", or delete the file). Learners are told apart by a random
browser ID; there is no login, so keep the server on your own machine.

## Cost and speed

Estimates, before GST:
- Transcription: about Rs 0.50 to 0.60 per 30-second answer (Rs 0.49 a minute, billed for the live stream, final pass and re-checks).
- Feedback model: about Rs 0.10 per attempt at Rs 10 per million input and Rs 25 per million output tokens; a repair or retry adds a call.
- "Hear it": one voice request per card part, cached on the server so repeats are free.

Measured on a 2-core cloud machine with a stand-in model (so no network or model
time): voice detection about 50 ms for a 4-second clip, language checks about
10 ms after a 2.6 s first load. **Not measured:** Sarvam, Gemini, Whisper, or
anything on your laptop.

## Testing

    npm test                                  # Node server and app logic
    pip install pytest
    python -m pytest backend/tests -q         # Python backend and every formula

Stand-in engines and models prove the logic only. They say nothing about accuracy
on real speech. `npm run evaluate` measures transcription against your own typed
references.

## Known limitations

- Nothing has been run against the real Sarvam or Gemini APIs or the real Whisper model.
- Phase 1 assumptions remain: Hinglish speakers, mobile first. The demos are two
  invented personas (Asha, confident; Priya, beginner) with text only, so they
  show no audio measurements.
- Grammar, meaning and language labels depend on one LLM call.
- The learner can answer unclear-word questions but cannot edit the transcript freely.
- If the coach's voice cannot be made, "Hear it" uses the phone's voice.
- See `CHECKLIST.md` for partial and blocked items.

Sources: [Sarvam chat API](https://docs.sarvam.ai/api-reference/chat/chat-completions),
[Sarvam-105B pricing](https://www.sarvam.ai/token-factory/models/sarvam-105b),
[Saaras modes](https://docs.sarvam.ai/api/api-guides-tutorials/models/saaras),
[faster-whisper](https://github.com/SYSTRAN/faster-whisper).

## Reconciliation method

**Feedback starts before she asks.** The server keeps the audio and the final words from the live stream.
The moment the stream ends it runs, in the background, the quick timing pass, the filler pass and the full
analysis, so no audio is uploaded after Done. "Get my feedback" only waits for what is still running (the
language model call is the longest part). If her shown words differ from what the server heard, it analyses
again with her words. If the server lost the stream copy, the browser uploads the audio instead.

This runs only with `CROSS_CHECK=1`. By default the app shows the live Sarvam words
straight away and feedback starts in the background, so the cards are usually
ready when she presses "Get my feedback".


1. **Normalise, for comparison only.** Case and punctuation are ignored, filler
   spellings are merged, and Devanagari is matched with Romanised Hindi and a few
   English words. Stored transcripts are never changed.
2. **Align** with Needleman-Wunsch (gap 1), using word times as a hint.
3. **Label** disagreements: substitution, insertion, deletion, repetition,
   filler, language, script, timestamp, possible grammar normalisation.
4. **Re-check** up to 3 disputed spans: both engines transcribe a short clip
   with about a second either side.
5. **Decide** each word:

| Situation | Decision |
| --- | --- |
| Both agree | Accept (uncertain if Whisper probability < 0.35 and the audio is silent) |
| Different words, one leads by 2 or more transcripts | Take it |
| Different words, neither a filler, Whisper probability >= 0.85 | Take Whisper |
| Different words otherwise | Show the likelier one, mark uncertain |
| Only one engine, no sound at that time | Reject |
| Only one engine, clips find it more often than not | Recover |
| Only one engine, not found again twice | Reject |
| Only one engine, Whisper probability >= 0.85, no contrary clip | Recover |
| Otherwise | Leave out, mark uncertain |

The thresholds are guesses that have not been tuned on labelled recordings.
Sarvam returns no word confidence, and no combined confidence score is made up.
Up to three uncertain words are put to the learner as a question; her answer is
stored as `learner_confirmed_transcript` and changes nothing else.

Segmentation differences are not labelled: Sarvam's REST response is compared
word by word, not segment by segment.

**Agreement** = 1 - (Levenshtein distance / longer token count). It is `null`
unless both engines produced words. **Agreement is not accuracy**: both can be
wrong in the same way.

### Measuring accuracy on real speech

1. With each speaker's permission, record WAV files and put them in
   `eval/recordings/` (ignored by git).
2. Copy `eval/reference.example.json` to `eval/recordings/reference.json`. Type
   exactly what was said, including mistakes and fillers. List grammar errors
   and code-switches that must survive.
3. With `npm run whisper` running (it uses the Node code): `npm run evaluate` (uses Sarvam credit).

It prints WER, CER, English and Hindi word recall, filler preservation, error and
code-switch preservation and time, for Sarvam alone, Whisper alone and the
reconciled text. WER = (substitutions + deletions + insertions) / reference
words. Case and punctuation are ignored and the two Hindi scripts count as
equal; nothing else is normalised. Do not assume the reconciled text is best
until these numbers show it.

| System | WER | CER | Fillers kept | Seconds |
| --- | --- | --- | --- | --- |
| Sarvam | not measured | | | |
| Whisper | not measured | | | |
| Reconciled | not measured | | | |

## getFeedback

Returns `{ praise, tryText, closer, text }`.

1. The base message is split into a strength (what comes before the fix) and
   one fix, written as `Try 'better' instead of 'yours'`.
2. The character and tone supply the opening, the "try" wording and the close.
3. The strength always comes first. Extra fixes are dropped.
4. Sentences with a blocked word or a score are dropped. If no strength is
   left, the character's `defaultStrength` is used.

A correction written in any other form is not picked up as a fix.

## Swapping in final artwork

Put the files in `public/avatars/` and change that character's `avatar` entry:

    "avatar": {
      "type": "image",
      "src": {
        "happy": "avatars/didi-happy.svg",
        "thinking": "avatars/didi-thinking.svg",
        "cheering": "avatars/didi-cheering.svg",
        "encouraging": "avatars/didi-encouraging.svg"
      }
    }

A missing expression uses `happy`. If a file cannot load, the placeholder is
shown. This covers image files (SVG, PNG, WebP, GIF). Lottie animations would
need a player added to `Avatar.jsx`.

## Assumptions

- Widths from 640px to 767px keep the bottom navigation and show the picker as
  two columns, because the brief did not cover this range.
- "No horizontal scrolling" applies to the page. The phone carousel swipes
  sideways inside its own area, with Previous and Next buttons as well.
- "Too hard?" switches to Gentle and then reads "Gentle tone is on".
- Character names, lines and Hinglish are first drafts. A Hindi speaker who
  knows the learners should review them.
- The choice of coach and tone is not saved after the page is closed.
- Sample lines have the same words in every tone; their clips differ in pace
  and temperature.
- Character clips have no browser-voice fallback. "Hear it" on the upgraded
  answer does, as the Phase 2 brief asked.
- The character screen shows the greeting and the tip. The other expression
  sample lines remain in `characters.json` but are not shown.

## Checked

In headless Chromium at 320, 375, 700, 768 and 1280px: no sideways page scroll
and no button smaller than 48px. Playback, stop and switching were
tested with the generated Sarvam clips. It has not been tried on a real phone.

Phase 2 was checked at 375, 768 and 1280px with a simulated microphone and
stand-in Sarvam and OpenAI servers. It has not been run against the real
speech-to-text services, with real speech, or on a phone.

Phase 2B was checked the same way, with a stand-in Whisper model. The real model
has not been downloaded or run.

The combined Phase 2 was checked at 375, 768 and 1280px with the real Python
service and stand-in speech and feedback models. Silero VAD was run on real MP3
speech.

## Asset licenses

| Asset | Use | License |
| --- | --- | --- |
| Placeholder avatars (`PlaceholderAvatar.jsx`) and navigation icons | Drawn for this project | Project's own; no third-party art |
| [Baloo 2](https://fontsource.org/fonts/baloo-2) via `@fontsource/baloo-2` | Headings | SIL Open Font License 1.1 |
| React, React DOM | App | MIT |
| Express, ws | Server | MIT |
| Vite, @vitejs/plugin-react | Build tools | MIT |

No DiceBear, Open Peeps, LottieFiles or AI-generated art is included yet. Check
and record the license of each file before adding it.
