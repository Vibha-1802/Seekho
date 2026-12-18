# P0 / P1 checklist and coverage

Status meanings:
- **Done**: computed from real input by code, with a unit test.
- **Done, needs LLM**: real code over events or labels from the language model. Tested with a stand-in model only; its accuracy on Hinglish is **unmeasured**.
- **Partial** / **Blocked**: see the limitation.

Sources: A = audio, T = transcript, L = LLM labels or events, H = attempt history, E = app events.
No value is mocked. When evidence is missing, the value is null with a reason.
Tests: m = test_math, s = test_scenarios, g = test_guard_llm, o = test_modules, p = test_progression, t = test_transcription_api (all in backend/tests).

## Module 1: English grammar and language

| Parameter | P | Status | Data | Method | Test | Limitation |
| --- | --- | --- | --- | --- | --- | --- |
| Grammar | 0 | Done, needs LLM | T, L | LLM patterns, grouped, guarded | s, g | Accuracy unmeasured |
| Articles | 0 | Done, needs LLM | T, L | category count | o | same |
| Subject-verb agreement | 0 | Done, needs LLM | T, L | category count; spaCy candidates raise reliability | o | spaCy misses many cases |
| Tense | 0 | Done, needs LLM | T, L | category count | o | unmeasured |
| Prepositions | 0 | Done, needs LLM | T, L | category count | o | unmeasured |
| Sentence structure | 0 | Done, needs LLM | T, L | category count | o | unmeasured |
| Incomplete sentences | 0 | Done, needs LLM | T, L | category; natural fragments removed | o | unmeasured |
| Code-switching | 0 | Done, needs LLM | T, L | English-Hindi transitions | m, s | depends on word labels |
| Vocabulary | 1 | Done | T | lemmas, unique / total lexical | o | length sensitive |
| Word choice | 1 | Done, needs LLM | T, L | category count | o | unmeasured |
| Repetition | 1 | Done | T | n-grams and immediate restarts | m | transcripts can drop repeats |
| Hindi linguistic influence | 1 | Done, needs LLM | T, L | category count | o | unmeasured |

## Module 2: speech maths

| Parameter | P | Status | Data | Method | Test | Limitation |
| --- | --- | --- | --- | --- | --- | --- |
| Speaking rate | 0 | Done | A, T | 60N/T | m | word based |
| Response latency | 0 | Partial | A | first speech from recording start | m | onset only; no question timestamp |
| Silent pauses | 0 | Done | A | Silero gaps >= 500 ms | m, t | VAD untested on noisy phone audio |
| Filled pauses | 0 | Done | T | confirmed and uncertain counted apart | m, t | engines often drop fillers |
| Pause frequency | 0 | Done | A | 60P/T | m | |
| Pause mean, max, std | 0 | Done | A | population std | m | |
| Self-correction | 0 | Done, needs LLM | T, L, A | quoted events; nearby pause noted | s | |
| Speech-to-silence | 0 | Done | A | S/Q | m | |
| English word ratio | 0 | Done, needs LLM | T, L | 100E/N | m | |
| Hindi word ratio | 0 | Done, needs LLM | T, L | 100H/N | m, s | |
| Switching frequency | 0 | Done, needs LLM | T, L, A | 60C/T | m | |
| Articulation rate | 1 | Done | A, T | 60N/S | m | not phonetic |
| Pause placement | 1 | Done, needs LLM | A, T, L | word times against sentence bounds | o | needs word times |
| False starts | 1 | Done | T, L | LLM events plus immediate restarts | m, s | pause is noted, not required |
| Speech continuity | 1 | Done | A | merged segments | m, o | |

## Module 3: Hindi-English

| Parameter | P | Status | Data | Method | Test | Limitation |
| --- | --- | --- | --- | --- | --- | --- |
| Hindi nouns / verbs | 0 | Done, needs LLM | T, L | word class labels | o, s | labels unmeasured |
| Switching after a pause | 0 | Done, needs LLM | A, T, L | pause then language change | m, o | needs word times |
| Hindi sentence structure | 0 | Partial | T, L | substitutions and complete Hindi sentences | o | counts only; no syntactic analysis of Hindi |
| English sentence completion | 0 | Done, needs LLM | T, L | completed / attempted | o | |
| Repeated Hindi phrases | 1 | Done, needs LLM | T, L | Hindi n-grams | o | |

## Module 4: meaning

| Parameter | P | Status | Data | Method | Test | Limitation |
| --- | --- | --- | --- | --- | --- | --- |
| Intent, relevance, clarity, communication success | 0 | Done, needs LLM | T, L | judgement with evidence | o | LLM judgement |
| Coherence, organisation | 1 | Done, needs LLM | T, L | judgement with evidence | o | LLM judgement |
| Topic coverage | 1 | Done, needs LLM | T, L | thought map, quoted only | o | |

## Module 5: behaviour

| Parameter | P | Status | Data | Method | Test | Limitation |
| --- | --- | --- | --- | --- | --- | --- |
| Long initial silence | 0 | Done | A | threshold 4 s | s | |
| Sudden switch to Hindi | 0 | Done, needs LLM | T, L | 3+ Hindi after 3+ English | o | |
| Abandoned sentence | 0 | Done, needs LLM | T, L | quoted event | o | |
| "Mujhe English nahi aati" | 0 | Done | T | pattern match and LLM event | s | |
| Self-correction | 0 | Done, needs LLM | T, L | quoted event | s | |
| Completing without assistance | 0 | Partial | E | completed with no hint events | - | the app has no hints, so this is always true |
| Asking for help | 0 | Done, needs LLM | T, L, E | explicit statement only | s | |
| Frequent restarts | 1 | Done, needs LLM | T, L | 3+ false starts | s | |
| Very slow speech | 1 | Done | A, T | under 60 wpm, or own history after 3 attempts | s | |
| Repeated apologies | 1 | Done, needs LLM | T, L | 2+ quoted apologies | s | |
| Asking for harder exercises | 1 | Done, needs LLM | T, L | explicit statement only | s | |

## Module 6: progression

| Parameter | P | Status | Data | Method | Test | Limitation |
| --- | --- | --- | --- | --- | --- | --- |
| Grammar improvement | 0 | Done, needs LLM | H, L | corrected / had opportunity | p | |
| Independent correction | 0 | Partial | H, L, E | corrected without hints | p | no hints in the app, so only one level occurs |
| Hint dependency | 0 | Blocked | E | needed hints / completed | p | the app offers no hints; calculator only |
| Hindi-to-English progression | 0 | Partial | H, L | embeddings plus LLM check | p | needs optional sentence-transformers; model never run |
| Repeated learning gaps | 0 | Done, needs LLM | H, L | per concept ID | p | |
| Knowledge transfer | 0 | Blocked | H, L | novel successes / novel chances | p | only one exercise exists, so no new context |
| Meaning preservation | 0 | Partial | H, L | embeddings plus LLM check | p | as Hindi-to-English |
| Teaching effectiveness | 0 | Done, needs LLM | H, E | observed success per strategy | p | only two strategies are delivered; not causal |
| Vocabulary retention | 1 | Done, needs LLM | H, L | reused / had chance | p | |
| Willingness to retry | 1 | Done | E | accepted / decided | p | |

## Coverage

56 rows (a row can group several items), none skipped.

| Priority | Done | Done, needs LLM | Partial | Blocked |
| --- | --- | --- | --- | --- |
| P0 (39) | 8 | 23 | 6 | 2 |
| P1 (17) | 7 | 10 | 0 | 0 |

So the mandatory work is **not** complete: 2 P0 items are blocked and 6 are partial.

Blocked: hint dependency, knowledge transfer. Partial: response latency, Hindi sentence structure,
completing without assistance, independent correction, Hindi-to-English progression, meaning preservation.
Also partial elsewhere: the learner can answer unclear-word questions but cannot free-edit the transcript.

## Not built (optional or out of scope)

LanguageTool, IndicLID, librosa. Sarvam-30B runs only if you set `SARVAM_30B_MODEL` (the hosted chat
docs do not list it). Node server not deleted: parity on a real recording has not been checked.

## Progress, encouragement and Hindi voice (latest brief)

| Item | Status | Data | Test | Limitation |
| --- | --- | --- | --- | --- |
| Keep attempts (transcripts, translated and corrected versions, metrics, cards, character, tone) | Done | SQLite | test_transcription_api | |
| Audio opt-in, play in Then vs now | Done | browser IndexedDB | voice.test.js | on that phone only |
| Delete my attempt / Delete all my recordings | Done | SQLite, IndexedDB | test_progress, test_transcription_api | |
| Compare with previous and first, stored | Done | stored attempts | test_progress | |
| Hindi thought now in English | Done, needs LLM | thoughts, rethought, embeddings | test_progress | without the optional embedding model, LLM check plus code checks only |
| Grammar concepts by ID, fix applied | Done, needs LLM | concept checks | test_progress | |
| Effort-only praise, bigger sentences note, baseline | Done | comparison | test_progress | |
| Then vs now | Done | stored attempts | browser check | |
| Practice chosen from the numbers | Done | metrics | test_progress | thresholds untested |
| English / Hindi switch, segments, English targets in English voice | Done | segments | test_progress, voice.test.js | real Sarvam voices not run |
| Slow and Normal for English targets | Done | | voice.test.js | |
| Say it with me | Done | Sarvam speech-to-text | voice.test.js (matching) | not tried on a real phone |
| Hindi banned words | Done | | test_progress | list can grow |
| Developer tabs: Progress comparison, Practice | Done | | browser check | |
| LLM rewording of claims | Not built | | | templates used instead, so no claim can be added |
| Romanised line under Hindi | Not built | | | optional in the brief |

## Games (latest brief)

| Item | Status | Test | Limitation |
| --- | --- | --- | --- |
| Calm feedback page, one invitation, Play / Maybe later, See my full answer | Done | browser (375px, typed demo) | |
| Selection in code, rank formula, uncertain evidence skipped, reasons in ?debug=1 | Done | test_games | thresholds untested |
| Pending games: one open, survive reload, no repeat in a row, Maybe later, dropped when said well | Done | test_games, browser | "session" is the browser tab |
| Meet your coach "A game for you" card | Done | browser | |
| Separate small LLM call, guarded, template fallback | Done | test_games | real Sarvam call not run |
| POST /api/games/check: contains(), pause check, open check, "didn't catch that" | Done | test_games | real microphone and Sarvam not run |
| Seven games with their own scene and interaction (Pause Architect removed) | Done | browser at 320px (all 8), full play of Time Post Office | other seven played only to Discover in the browser |
| Hint, Hear it, Try again, Skip, move on after two tries, end screen | Done | browser | |
| Context fillers (like, actually, basically, you know, matlab) | Done, needs LLM | test_games | |
| Background verbatim filler pass | Done | test_games (evidence only) | real Sarvam not run; extra cost |
| Fast articulation threshold for Listening Camera | Done | test_games | marked untested |
| Games table, delete with attempt and with Delete all | Done | test_games | |
| memory_collector swap | Not built | | optional |
