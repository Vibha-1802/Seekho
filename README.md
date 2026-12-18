##(DEMO VIDEOS : https://drive.google.com/drive/folders/1O9mjUtJaBfNzAKkTdPM00aBRVisXfVRp?usp=sharing)
---
## Contents

1. [Set up and run](#1-set-up-and-run)
2. [What the learner experiences](#2-what-the-learner-experiences)
3. [System diagram](#3-system-diagram)
4. [The pipeline, step by step](#4-the-pipeline-step-by-step)
5. [Reasoning from first principles: where we did not take the obvious approach](#5-reasoning-from-first-principles)
6. [Ambiguities in the brief and the assumptions we made](#6-ambiguities-and-assumptions)
7. [Optimising the pipeline: what is done and what comes next](#7-optimising-the-pipeline)
8. [How the numbers are calculated](#8-how-the-numbers-are-calculated)
9. [Games: what each one is and what triggers it](#9-games)
10. [Configuration](#10-configuration)
11. [API](#11-api)
12. [Project structure](#12-project-structure)
13. [Privacy, data and cost](#13-privacy-data-and-cost)
14. [Testing and evaluation](#14-testing-and-evaluation)
15. [Known limitations and what has not been verified](#15-known-limitations)

---

## 1. Set up and run

### What you need

| Tool | Version | Why |
| --- | --- | --- |
| Node.js | 20.19+ or 22.12+ | The React app (Vite) and its tests |
| Python | **3.11** | The backend. Tested on 3.11; torch and spaCy wheels may be missing for newer versions |
| A Sarvam API key | | Speech-to-text, the feedback model, and the coach's voice |
| Gemini API key | optional | A second feedback model for comparison or fallback |
| FFmpeg | optional | Only for audio that is not the app's own 16 kHz WAV |

### One-time setup (Windows Command Prompt)

```bat
cd C:\path\to\seekho
npm install

:: Create the Python environment with 3.11 specifically.
py -0                                   :: lists the Pythons you have
py -3.11 -m venv .venv                  :: or: py -V:Astral/CPython3.11.18 -m venv .venv  (if installed with uv)
.venv\Scripts\activate
python --version                        :: must say 3.11.x

pip install -r backend\requirements.txt               :: large: torch, spaCy, Silero VAD, faster-whisper
pip install -r backend\requirements-optional.txt      :: optional: sentence-transformers for meaning checks

copy .env.example .env                  :: then put your key in .env: SARVAM_API_KEY=...
```

On macOS or Linux, use `python3.11 -m venv .venv`, then `source .venv/bin/activate`.

### Every time (two terminals)

```bat
:: Terminal 1: the backend (holds the keys, transcribes, analyses, stores)
.venv\Scripts\activate
npm run server                          :: http://127.0.0.1:8787

:: Terminal 2: the app
npm run dev                             :: open the address it prints
```

- **Developer view:** open `http://localhost:5173/?debug=1`. It adds the measurement dashboard, a model picker
  and a log.
- **Production:** `npm start` builds the app and serves it from the backend on port 8787.
- **On an Android phone:** use USB port forwarding in `chrome://inspect`. The microphone works only on
  `localhost` or https.

### Common setup problems

| Symptom | Cause and fix |
| --- | --- |
| `Unable to copy ... venvlauncher.exe` | You ran `python -m venv .venv` while a venv was already active. Run `deactivate`, then `rmdir /s /q .venv`, then make it again |
| `py -3.11`: "No suitable Python runtime found" | A Python installed by `uv` is listed under another name. Use the exact name from `py -0`, for example `py -V:Astral/CPython3.11.18` |
| `403 Forbidden` on `/reconcile` or `/api/analyse` | An old backend. The dev proxy rewrites `Host`, and the origin check now allows `localhost` talking to `127.0.0.1`. Pull the latest code and restart |
| Changes do not appear | Restart the backend after any Python change (`Ctrl+C`, `npm run server`) and reload the page |
| Starting fresh as a new learner | Press "Delete all my recordings" on the feedback page, then clear site data in the browser (F12 → Application → Storage → Clear site data). See [section 13](#13-privacy-data-and-cost) |

### Tests

```bat
npm test                                :: 45 Node tests: feedback rules, transcription session, voice, recordings
python -m pytest backend\tests -q       :: 113 Python tests: every formula, guard rule, game rule and endpoint
npm run build                           :: production build
```

---

## 2. What the learner experiences

**Choosing a coach (Phase 1).** There are five coaches: Didi, Bhaiya, Pari, Student Buddy and Bruno. Each has
three tones (Gentle, Playful, Energetic) and four expressions (happy, thinking, cheering, encouraging), plus a
read-aloud preview and a chat preview. Their voices are Sarvam Bulbul clips generated once and kept in
`public/audio/`, so they play without a key.

**Speaking.** On "Tell me about yourself" she presses Record and speaks for up to 30 seconds. Her words appear
live as she talks. Three typed demos ("Load demo") skip the microphone: a confident learner (two attempts)
and a nervous beginner.

**Reviewing.** When she presses Done, her words appear at once, exactly as the live transcript showed them.
She can listen back, record again, or delete the recording. Feedback is already being prepared on the
server before she asks for it.

**Feedback: one calm page.** "Get my feedback" opens:

- **One specific strength**, in her coach's voice and tone.
- **How far you've come.** On her first try this is a welcome message. On later tries it shows up to three wins,
  each backed by a real measurement against her previous and first attempts, with soft ticks and no scores.
  If nothing measurably improved, it shows only true effort ("You tried again", "You spoke for 24 seconds").
- **"Would you like to play a game?"** This offers one game (out of up to 3 from this recording), with a line
  about why it suits her.
- **"See my full answer"** opens her answer, upgraded into simple English, on its own screen, with Hear it and
  Say it with me.
- **"Too hard?"** switches to the Gentle tone and simpler wording.
- **Other buttons:** Try it again, Not now, and "Keep my recordings on this device" (opt-in).
- **Deleting:** "Delete my attempt" and "Delete all my recordings".

If no game fits, the page shows the older cards instead: "You knew what to say" (her Hindi with its English),
one "Try this", and one practice idea chosen from her numbers.

**Explain in English or Hindi.** A switch puts every explanation into Hindi (Devanagari), spoken in a Hindi
voice. Every English phrase she should copy (the fix, the upgraded answer, the game sentences) is always
spoken in an **English** voice, even in the middle of a Hindi explanation. "Hear it slowly" slows only the
English.

**Say it with me.** She hears a phrase, says it, presses Stop, and sees what was heard, with a gentle message.
There is no score.

**Games.** These are short, full-screen and one at a time, each with its own scene. Each game goes Notice →
Discover → Understand → Say it. Hint, Hear it, Try again and Skip are always there. After the last step:
"Next game (2 of 3)", "Record my answer again" or "Done for now". See [section 9](#9-games).

**When an answer cannot be followed** (fragments like "देता। Hi. Don't. 9. What?"), she gets a kind
"Let's try that once more" popup with sentence starters instead of a game. "Record again" also removes that
attempt, so it never becomes her "first try".

**Then vs now.** This puts her first and latest answers side by side, with Hindi parts highlighted and their
English shown. It also plays both recordings if she opted in to keeping them.

**Meet your coach.** When she comes back, an unplayed game from her latest recording can appear here as
"A game for you".

---

## 3. System diagram

```mermaid
flowchart LR
  subgraph Browser["Browser (React, Vite)"]
    MIC["Microphone<br/>16 kHz PCM worklet"] --> SESS["Transcription session"]
    SESS -->|"live words"| UI["Record → Review → Feedback → Games"]
    UI --> IDB[("IndexedDB<br/>opt-in recordings")]
  end

  subgraph Backend["Python FastAPI backend :8787 (holds every key)"]
    WS["/stream relay<br/>keeps a copy of audio + final words"]
    PREP["Background preparation<br/>starts when the stream ends"]
    ANA["Analysis orchestrator<br/>modules 1-6, guard, patterns,<br/>progress, practice, games, segments"]
    GAMES["/api/games<br/>content + round checks"]
    TTS["/api/tts<br/>speaks only stored text"]
    DB[("SQLite data/didi.db<br/>attempts, events,<br/>comparisons, games")]
    VAD["Silero VAD"]
    SPACY["spaCy en_core_web_sm"]
    EMB["sentence-transformers<br/>(optional)"]
    WH["faster-whisper<br/>(only with CROSS_CHECK=1)"]
  end

  subgraph Sarvam["Sarvam AI"]
    STTWS["saaras:v4 streaming<br/>codemix"]
    STTREST["saaras:v4 REST<br/>codemix timings + verbatim fillers"]
    LLM["sarvam-105b chat"]
    BUL["Bulbul text-to-speech<br/>hi-IN and en-IN"]
  end
  GEM["Gemini Flash<br/>(optional fallback)"]

  SESS <-->|"WebSocket PCM ⇄ words"| WS
  WS <--> STTWS
  WS --> PREP
  PREP --> STTREST
  PREP --> ANA
  ANA --> VAD & SPACY & EMB
  ANA -->|"one call per recording"| LLM
  ANA -.->|"if Sarvam fails"| GEM
  ANA --> DB
  UI -->|"Get my feedback<br/>(usually already done)"| ANA
  UI --> GAMES --> LLM
  GAMES --> STTREST
  UI --> TTS --> BUL
  WH -.-> ANA
```

### What happens during one recording

```mermaid
sequenceDiagram
  participant L as Learner
  participant B as Browser
  participant S as Backend
  participant V as Sarvam
  L->>B: Record
  B->>S: WebSocket /stream (PCM chunks)
  S->>V: relay audio (saaras:v4 streaming)
  V-->>S: partial and final words
  S-->>B: same messages (live transcript on screen)
  L->>B: Done
  B->>S: end
  S-->>B: session.end, review screen at once
  Note over S: the stream ends, and the server already has the audio and words
  par background, before she asks
    S->>V: REST codemix pass (word timings)
    S->>V: REST verbatim pass (filler evidence)
  end
  S->>S: VAD, spaCy, maths
  S->>V: one feedback LLM call
  S->>S: guard, modules, progress, practice, games, save
  L->>B: Get my feedback
  B->>S: /api/analyse (stream id, words she saw)
  S-->>B: result already prepared (or waits for the rest)
  L->>B: Play
  B->>S: /api/games (content, prepared while she read)
```

---

## 4. The pipeline, step by step

### How we made the pipeline fast

The simple design is to record all 30 seconds, upload the file, transcribe it, and analyse only when she
presses "Get my feedback". She would wait for every step in turn, after she has already finished speaking.
We changed two things so that most of the work is done before she asks.

**1. Transcription happens while she speaks, over a WebSocket.**

- The browser does not wait for the 30 seconds to end. It sends the audio in 100 ms chunks
  (`public/pcm-worklet.js`) over a WebSocket to the backend's `/stream`.
- The backend relays each chunk to Sarvam's streaming speech-to-text at once. Sarvam sends words back as they
  are recognised (`transcript.partial`, then `transcript.final` for each sentence), and the backend passes them
  straight to the browser.
- Her words therefore appear on screen as she says them. When she presses Done, the transcript is already
  there, and the review screen opens in about 0.2 s instead of after a full upload and re-transcription.

**2. Feedback starts by itself, the moment the stream ends.**

- While relaying, the backend keeps a copy of the audio and the final words in memory. When Sarvam's
  `session.end` arrives, `finish_stream` creates the recording record and starts `prepare()` in the
  background (`backend/app.py`). Nothing needs to be uploaded after Done.
- `prepare()` runs the two Sarvam REST passes (word timings and fillers) **at the same time**, then the full
  analysis (4.3) with one language-model call.
- At the same moment, the review screen asks for feedback in the background
  (`src/components/SpeakFlow.jsx`). When she presses "Get my feedback", `/api/analyse` returns the prepared
  result, or waits only for what is left. If she never opens the feedback, that attempt is deleted.
- If her words differ from what the server heard, the background analysis is cancelled and a new one runs
  on her words. If the server lost its copy, the browser uploads the audio and asks again.

| Step | Simple design | Our pipeline |
| --- | --- | --- |
| Transcription | Starts after the 30 s recording ends, on an uploaded file | Runs while she speaks, word by word over a WebSocket |
| Review screen | After upload and transcription | About 0.2 s after Done |
| Analysis | Starts when she presses "Get my feedback" | Starts when the stream ends, while she reads her words |
| "Get my feedback" | Waits for the whole analysis | Usually ready at once (0.1 s in the stand-in test) |

The backend prints `Feedback ready in the background X s (Sarvam passes A s, analysis B s)` after each
recording, so the time saved can be measured. Other speed-ups, and what comes next, are in
[section 7](#7-optimising-the-pipeline).

### 4.1 Capture and live transcription

- **Capture.** The browser records 16 kHz mono PCM with an AudioWorklet (`public/pcm-worklet.js`), for 30
  seconds at most.
- **Live words.** The audio streams over a WebSocket to the backend's `/stream`, which relays it to Sarvam's
  streaming speech-to-text (`saaras:v4`, `codemix`, `hi-IN`). The key never reaches the browser. Sarvam's
  messages come back unchanged, so her words appear as she speaks.
- **A copy kept on the server.** The relay also keeps a copy of the audio and the final words, in memory only.
  When the stream ends, the backend creates the recording record and **starts all the work** (4.2 and 4.3)
  before she presses anything.

### 4.2 Final transcript and timings

The words she sees are the words that are analysed. The backend makes two more Sarvam REST passes **at the
same time**:

| Pass | Mode | Used for |
| --- | --- | --- |
| Timing pass | `codemix`, word timestamps | When each word was said: pauses between words, switches after a pause |
| Filler pass | `verbatim` | "umm/uh/हम्म" counts only. The codemix transcript tends to drop fillers. This never changes the transcript |

Her shown words are aligned to the timing pass word by word, so every word gets a time.

**Optional two-engine check (`CROSS_CHECK=1`).** This brings back the Phase 2B design:
- Sarvam (verbatim) and local faster-whisper transcribe the whole recording in parallel.
- The two transcripts are aligned (Needleman-Wunsch), and disagreements are labelled.
- Up to 3 disputed clips are re-checked by both engines.
- Words still unclear are put to her as "Did you say…?" questions.

It is **off by default**. In real use it was slow, it asked too many questions, and Sarvam's verbatim mode
wrote English words in Devanagari ([section 5](#5-reasoning-from-first-principles)). The reconciliation rules
are still in `backend/transcription/reconcile.py`, and `npm run evaluate` measures both engines against typed
references.

### 4.3 Analysis (`backend/analysis/orchestrator.py`)

Every module is timed and isolated. If one fails, `module_errors` says which one, and the rest still run.

1. **Tokens.** Each word is described: script, filler or not (including Devanagari hesitation sounds like
   "अं।" and "आ।"), and whether it was uncertain.
2. **Voice activity detection (Silero).** Exactly when she was speaking and when she was silent. Offsets are
   kept on the original timeline.
3. **spaCy** on English spans: word roots, likely agreement slips, and checks that nothing new was added.
4. **One language-model call** (`sarvam-105b`; Gemini if it fails; retried once with a JSON repair) returns
   structured JSON, validated with Pydantic:
   - a language label for every word, in context (no dictionary guesses, so "main" is judged by sentence)
   - sentence boundaries
   - grammar patterns with stable concept IDs
   - events: false starts, abandoned sentences, apologies, fillers used in context
   - the thought map, meaning and relevance judgements
   - the cards' text in English and Hindi
   - practice material, and checks against her earlier attempts

   Her transcript is passed as data, never as instructions.
5. **Guard** (`guard.py`). This removes anything that could mislead or hurt. A correction or text is dropped if:
   - its "original" is not in her transcript
   - it is a no-change correction
   - it "fixes" valid Indian English (`config/indian_english.json`)
   - it sits on uncertain words
   - spaCy contradicts it
   - it uses banned words in English or Hindi (wrong, mistake, error, bad, fail, गलत, ग़लती, बुरा, असफल, …)
   - the upgraded answer adds a name or place she did not say
   - it repeats a fact in an upgraded answer ("My name is Vibha. My name is Vibha in Hindi.")
   - it is a blank to fill ("I like to [do something]")
   - it describes her instead of saying her idea ("She adds more information after a pause")

   Learner text in Devanagari where English is expected is also dropped. Every action is logged.
6. **Modules 1 to 5:** grammar and vocabulary; speech maths; Hindi-English mixing; meaning; behaviour signals.
7. **Patterns:** a feature vector, normalisation, observed proportions A to F, Beta-Binomial smoothing, and six
   internal support indices with coverage. These are never shown to her.
8. **Progress** (`compare.py`): this attempt against her previous and her first. Each claim is built in code
   with the data behind it, and saved as a `comparisons` row.
9. **Progression** (Module 6): grammar improvement, vocabulary retention, retry acceptance and so on, from
   stored history.
10. **Practice** (`practice.py`): one practice idea chosen from the numbers (used when there is no game).
11. **Answer check and games** (`games.py`): whether the answer can be followed; up to 3 games ranked by
    evidence.
12. **Segments** (`segments.py`): every card in English and Hindi as `{text, lang, role}`, so English targets
    are always spoken in an English voice.
13. **Save** to SQLite. Audio is never written to disk.

---

## 5. Reasoning from first principles

The brief described *what* to build. For each part we asked what the learner needs, and in several places
the obvious approach was the wrong one.

| Obvious approach | Why we did not keep it | What we did instead |
| --- | --- | --- |
| **Transcribe twice and reconcile** (two engines must be more accurate) | Agreement is not accuracy: both engines can be wrong the same way. In real use it doubled the wait, asked "Did you say this or this?" too often, and Sarvam's verbatim mode wrote her English in Devanagari ("विबाह" for Vibha) | Show the live codemix words at once; use REST passes only for timings and fillers. The two-engine check stays as an option with an evaluation script, to switch on only if measurements show it helps |
| **Analyse when she presses "Get my feedback"** | She waits for an upload, a re-transcription and the model, after asking | The server keeps the live stream's audio and starts everything when the stream ends. Pressing the button usually finds the answer ready |
| **Let the language model score her** | Models are not reliable at arithmetic and cannot be audited | The model only labels (language, sentences, patterns, events, meaning). Code computes every number and shows its working in `?debug=1` (for example `60 × 11 ÷ 3.84 = 171.875`). Missing evidence is `null` with a reason, never zero |
| **Show every mistake** | A list of faults is what makes learners stop speaking | One strength first, one fix, one game invitation. The other games from this recording come one at a time, only if she wants them |
| **Gamify with points, lives and timers** | Points turn practice into a test | No scores, lives, countdowns, leaderboards or red marks. A game ends kindly, and "Skip" has no penalty |
| **Faster speech, fewer pauses, less Hindi = better** | A nervous beginner speaking fast is not progress; Hindi is how she thinks | None of these counts as a win by itself. Less Hindi counts only when the same idea is now said in English with its meaning kept |
| **Treat Hindi as an error** | She knew what to say; she lacked the English | "You knew what to say" shows her Hindi and its English. Language Backpack turns Hindi phrases into English to keep |
| **Detect language with a dictionary** | "main", "to", "do" are both Hindi and English | Language is labelled by the model in context. Code checks its answers against the transcript |
| **Treat repetition as one thing** | "I like like dancing" (a stumble) and "I like books. I like music. I like cricket." (overuse) need opposite help | Stumbles get "say it once, smoothly". Overuse gets "another word that fits", with her own word still an option |
| **Use the transcript's full stops as sentence ends** | Speech-to-text puts a full stop wherever she paused, so "I. Learn English. My father work. Bank." looks like five sentences | Sentence boundaries come from the model, not from punctuation, and games need a real sentence of 3+ English words |
| **Always pick some game** | A game built from fragments ("I am giving something. Hello. Nine.") is nonsense | If the answer cannot be followed, she is asked to try again, and that attempt is not kept |
| **Keep audio to show progress** | Her voice is personal | Audio stays in memory for 30 minutes at most. "Then vs now" replays audio only if she opts in, and then only from her own browser |
| **Generate game content with the model** | Models invent facts and contradict themselves (one asked "What will you do tomorrow instead of college?" with the answer "I will go to college tomorrow.") | Templates built from her stored words always work. The model may add made-up situations, which the guard checks. Instructions shown to her are written in code, so they cannot contradict the target |
| **Check a spoken answer with a similarity score** | An 80% word match accepts "My father work in a bank" for "works" | Grammar rounds require the corrected words in order (`contains()`). Open answers are checked by the model against the real question, with a phrase check as fallback |

---

## 6. Ambiguities and assumptions

| Unclear in the brief | Assumption we made | Where to change it |
| --- | --- | --- |
| Who the learner is | A 22-year-old woman in small-town India, Hinglish speaker, on a mobile phone, beginner by default | `characters.json`, `games.json` (`readiness_confident`) |
| "Beginner" vs "confident" | Beginner unless the internal `independent_practice_readiness` index is known and at least 0.6. Beginners get Hindi hints | `config/games.json` |
| How many games to show | One game per issue *type*, up to 3 per recording, offered one after another. Nothing carries over to the next recording (the developer asked for this after testing) | `max_games` in `config/games.json`, `after_attempt` in `games.py` |
| What counts as a pause | A silent gap of 500 ms or more inside the answer; "long" is 2 s or more; 4 s before the first word is a long initial silence | `config/thresholds.json` |
| What counts as a filler | um, uh, hmm (and Devanagari sounds such as अं, standalone आ, हम्म); "like", "actually", "basically", "you know", "matlab" only when the model quotes them as fillers *and* code agrees ("I like cooking" never counts) | `text.py`, `tokens.py` |
| Fast speech | Articulation rate of 220 words a minute or more, **untested**, and only together with an unfinished or restarted sentence | `fast_articulation_wpm` in `config/games.json` |
| "Session" for "Maybe later" | The browser tab, including reloads (`sessionStorage`) | `services/transcription/api.js` |
| Learner identity | A random ID in the browser's local storage; no login | `services/analysis.js` |
| Response latency | Measured from the start of the recording, not from the end of the question (there is no question audio timestamp) | `speech_math.py` |
| Hint dependency, knowledge transfer | Shown as "unavailable": the app has no hints in the main answer and only one exercise | `progression.py`, `CHECKLIST.md` |
| Feedback model choice | Sarvam-105B first, then Gemini, as the brief listed. **This is not the result of a test**; the evaluation harness is ready for annotated transcripts | `backend/llm/providers.py`, `eval/` |
| Character names, Hinglish lines | First drafts; a Hindi speaker who knows the learners should review them | `src/data/characters.json` |
| Character clips vs "Hear it" | Character clips are Sarvam only (the developer did not want generated voices). "Hear it" falls back to the phone's voice, as the later brief asked | `utils/voice.js` |
| Widths 640 to 767 px | Bottom navigation kept, picker in two columns | `styles.css` |
| Recording permission | The person using the app records herself; recordings for evaluation need each speaker's permission | [Section 14](#14-testing-and-evaluation) |

---

## 7. Optimising the pipeline

### Already done

| Optimisation | Effect |
| --- | --- |
| **Start feedback when the stream ends.** The server keeps the live audio and words, so nothing is uploaded after Done | Removes a ~1 MB upload and a round trip before analysis can start |
| **Prefetch in the browser.** The review screen asks for feedback in the background. If she never opens it, that attempt is deleted | Pressing "Get my feedback" usually opens cards at once (0.1 s in the stand-in test) |
| **Show live words, not a second transcript.** The two-engine check is off by default | The review screen appears about 0.2 s after Done instead of after a full re-transcription |
| **Both Sarvam REST passes run at the same time** (timings and fillers) | The analysis starts after the slower of the two, not after both |
| **Whisper loads only when `CROSS_CHECK=1`** | No 0.5 GB model, no CPU load and no memory use by default |
| **One model call per recording**, with all labels requested in one JSON | One network round trip instead of one per module |
| **Game content prepared ahead.** The offered game is built while she reads the feedback, and the next game while she finishes the current one | Play opens without waiting |
| **Voice cache.** Each spoken segment is cached by text, language, speaker and pace | Repeats of "Hear it" cost nothing and are instant |
| **Re-check cache** (cross-check mode). Clip results are cached per session | No repeated paid calls for the same clip |
| **Module isolation and timing.** Each module's time is reported in `processing_times` | Slow parts are visible in `?debug=1` |

### Next steps, in priority order

1. **Measure first.** The backend prints `Feedback ready in the background X s (Sarvam passes A s, analysis B s)`
   after each recording. Collect these from real recordings before changing anything.
2. **Make the model call smaller.** Per-word language labels are the largest part of the output. Options:
   label only words with Devanagari or ambiguous words (code can label plain English), or ask for spans
   instead of words. Output tokens set the latency, so this is likely the biggest single win.
3. **Split the call.** A small, fast first call for the strength and the bridge (what she sees first), and the
   full analysis second. This needs care to stay at "one call's worth" of cost.
4. **Use the live stream's timestamps.** If Sarvam's streaming messages carry word times, the REST timing pass
   could be dropped. It is kept for now because streaming partials are revised.
5. **Drop the verbatim filler pass when it adds nothing.** Track how often it finds fillers the codemix pass
   missed. If rarely, turn it off (`FILLER_PASS=0`) to save one speech-to-text call per recording.
6. **Pre-generate common voice lines.** Fixed strings ("Try saying:", game instructions) can be generated once,
   like the character clips.
7. **Whisper, if cross-check returns:** use `base` or `small.en` only for English spans, `int8`, `beam_size=1`,
   and a GPU (`WHISPER_DEVICE=cuda`, `WHISPER_COMPUTE=int8_float16`). Re-check only disputed spans (already
   so). Run it only when Sarvam's output looks unreliable, not on every recording.
8. **Run without the laptop.** A small server would keep Silero, spaCy and the database warm; a hosted Postgres
   would replace SQLite for many learners.

---

## 8. How the numbers are calculated

Every number is computed in code. In `?debug=1`, each one shows its working with her own values, and the
browser recomputes the ratios as a second check.

**Symbols:** T total seconds, S speaking seconds (Silero), Q = T − S, N words without fillers, E English, H
Hindi, U other, P pauses inside the answer, F confirmed fillers, C English-Hindi switches.

| Measure | Formula |
| --- | --- |
| Speaking rate | 60 × N ÷ T |
| Articulation rate | 60 × N ÷ S |
| Speech occupancy / non-speech | 100 × S ÷ T, 100 × Q ÷ T |
| Speech-to-silence | S ÷ Q |
| Pause frequency | 60 × P ÷ T (a pause is a silent gap ≥ 500 ms) |
| Pause mean / longest / spread | mean, max, population standard deviation of pause durations |
| Filler frequency | 60 × F ÷ T |
| Language mix | 100 × E ÷ N, 100 × H ÷ N, 100 × U ÷ N |
| Switching frequency | 60 × C ÷ T (switches only between words labelled English and Hindi) |
| Vocabulary | unique ÷ total content words (spaCy lemmas) |
| Completed English sentences | completed ÷ attempted |

- **Normalisation:** clip((x − lower) ÷ (upper − lower), 0, 1).
- **Observed proportions** A to F (for example, pauses before a switch ÷ switches with timing).
- **Beta-Binomial:** with prior Beta(1, 1), k of n gives mean (k + 1) ÷ (n + 2), so 4 of 5 gives 0.7143, with a
  95% interval. Speech events are not independent, so these intervals are too narrow.
- **Support index** = Σ(weight × feature) ÷ Σ(weight), over the features that exist. Coverage = available weight ÷
  total weight. An index is shown only if coverage is at least 0.5.
- **Progression:** each measure is a ratio over real chances, for example concepts corrected ÷ concepts she had
  a chance to use. Without an earlier attempt or a chance, the result is "unavailable".
- **Game rank** = 3 × affects_communication + min(count, 3) + seen_before.

There are four kinds of number, kept apart:
- **Measured statistics:** durations, pauses and counts.
- **Observed event proportions:** A to F.
- **Heuristic indices:** the six support values. Internal only.
- **Validated probabilities:** none.

Every threshold is an untested assumption in `backend/config/`.

---

## 9. Games

Games turn one slip into a short practice. Each game is built from **her own sentence**, so she practises what
she actually said, not a textbook example. After the feedback page she is asked "Would you like to play a
game?" She can play it or say no; nothing is lost either way.

The code is in `backend/analysis/games.py` (choosing, content, checking) and `src/games/` (one scene per game).
Titles, reasons and thresholds are in `backend/config/games.json`.

### 9.1 How a game is triggered

```
her recording
   │
   ▼
analysis (transcript, fillers, speed, thought map, grammar patterns from the model)
   │
   ▼
Can the answer be followed? ── no ──► "Let's try that once more" popup with sentence starters.
   │ yes                               No game. "Record again" deletes that attempt.
   ▼
Look for evidence for each of the 7 games (table in 9.2)
   │
   ▼
Rank what was found (9.4) and keep the top 3, at most one of each game
   │
   ▼
"Would you like to play a game?" → Game 1 of 3 → "Next game (2 of 3)" → … → "Done for now"
```

**When she gets the popup instead of a game.** Any one of these is enough:
- the model judged `communication_success` or `relevance` as "no";
- fewer than 4 words, not counting fillers;
- no real sentence: none has 3+ English words with English making up at least 60% of it, **and** either half
  the sentences are one or two words, or there are fewer than 6 English content words.

**When nothing is found.** If the answer can be followed but no game has enough evidence, the feedback page
shows the older cards instead ("You knew what to say", one "Try this" and one practice idea).

### 9.2 The seven games and what triggers each

| Game | Triggered by | Example of what she said | What she practises |
| --- | --- | --- | --- |
| **Language Backpack** | An idea she said in Hindi | "मेरे पापा bank में काम करते हैं" | Saying that idea in English |
| **Time Post Office** | A **tense** slip | "Yesterday I go to market" | Past, present or future verb |
| **Family Group Chat** | A **he/she verb** slip (subject-verb agreement) | "My father work in bank" | "works", "goes", "has" |
| **Lost and Found Desk** | A **missing small word** (article or preposition) | "I live Jaipur" | in, on, at, near, a, the … |
| **Movie Director** | **Jumbled order** or an **unfinished** sentence | "I like to." | Who + doing what + what, and finishing the idea |
| **Thinking Café** | **3 or more fillers** | "I um am uh studying hmm B.Com" | A quiet pause instead of "umm" |
| **Listening Camera** | **Very fast** speech **plus** unfinished or restarted sentences | Many ideas run together | One idea at a time |

The details of each trigger, taken from the code:

**Language Backpack** ("You knew what to say in Hindi. Let's pack the English way to say it.")
- *Triggered when:* the thought map has a part she said in Hindi (or the Hindi bridge card exists), and
  - it has at least **2 real Hindi words**: hesitation sounds like "हम्म" or "उम्म" do not count;
  - its English meaning is **one sentence of 3+ words**, in English, and passes the guard.
- *Not triggered when:* it is a single Hindi word or only a hesitation sound. Two Hindi parts with the same
  English become one card.
- *What she does:* flips a card from Hindi to English, packs it in the bag, says it, then uses it in a
  made-up situation. Up to 3 cards.

**Time Post Office** ("One sentence can show its time more clearly. Post it to the right mailbox.")
- *Triggered when:* the model reports a pattern in category `tense` with a corrected sentence.
- *What she does:* posts the letter to Past, Present or Future, picks the verb, says it. The second letter is
  another event from her own transcript, set in a different time.

**Family Group Chat** ("Talking about other people changes the verb a little. A chat makes it easy.")
- *Triggered when:* the model reports a pattern in category `subject_verb_agreement`.
- *What she does:* picks the right reply in a made-up family chat and says it. The model may add other people
  ("my parents work") so she sees the verb change.

**Lost and Found Desk** ("A small word can make your meaning exact. Find the one that fits.")
- *Triggered when*, either:
  - the model reports a pattern in category `articles` or `prepositions`; or
  - the thought map shows the only difference between what she said and what she meant is 1 or 2 added small
    words (in, on, under, beside, at, near, from, to, a, an, the). This catches "I live Jaipur" → "I live in
    Jaipur" even when the model did not list it as a pattern.
- *What she does:* picks the missing word at a help desk or on a map, then says the whole sentence.

**Movie Director** ("One idea was not finished. Direct the scene and finish it your way.")
- *Triggered when*, any of:
  - the model reports a pattern in category `sentence_structure` or `incomplete_sentence`;
  - the model's suggestion has a blank placeholder such as "I like to [do something]";
  - the model marked a sentence as abandoned (she stopped partway), with 2+ English words.
- *What she does:* places Who / Doing what / What cards in order, or, for an unfinished sentence, finishes the
  scene her own way. Any sensible ending is accepted.

**Thinking Café** ("You used some 'umm' sounds while thinking. Here you can practise taking a quiet moment instead.")
- *Triggered when:* there are **3 or more fillers** (`min_fillers`). The count is the larger of the fillers in
  the shown transcript and the fillers in the background verbatim pass. "um", "uh", "hmm" and standalone
  Devanagari sounds like "उम्म" count; "like" after "I" or "to" does not.
- *Not triggered when:* the filler-heavy sentence has fewer than 2 English words once fillers are removed.
- *What she does:* takes a quiet "brewing" moment, then says the order. In the last round there is no button.
- This is the only game that does not affect being understood, so it ranks lowest (see 9.4).

**Listening Camera** ("You shared many ideas quickly. Let's give each one its own photo.")
- *Triggered only when all of these hold:*
  - her audio is available;
  - articulation rate is **220 words a minute or more** (`fast_articulation_wpm`; an **untested** threshold);
  - at least one sentence is unfinished or restarted;
  - the thought map has 2+ ideas that can be said in English.
- Fast speech alone never triggers it.
- *What she does:* says one idea at a time; each one becomes a photo in an album.

**Grammar slips that never become a game:** a pattern with uncertain words from speech-to-text, or one she
fixed herself while speaking. These are listed under "skipped" in the developer view.

### 9.3 Beginner or confident

Each game has a beginner and a confident version. She is a **beginner** unless the internal
`independent_practice_readiness` index is known and at least `0.6`. Beginners get Hindi hints and choices to
pick from; confident learners get fewer ready-made answers.

### 9.4 Which games win when several are found

```
rank = 3 × affects_communication + min(count, 3) + seen_before
```

- `affects_communication` is 1 for every game except Thinking Café (0), so a slip that changes the meaning
  always beats fillers.
- `count` is how many times it happened, capped at 3, so one very frequent slip cannot crowd out the rest.
- `seen_before` is 1 if the same pattern was in an earlier recording, or she was given that game before.
- Ties follow a fixed order: Thinking Café, Listening Camera, Backpack, Post Office, Group Chat, Lost and
  Found, Movie Director.

Example: two tense slips, also seen last time = 3 + 2 + 1 = **6**. Five fillers = 0 + 3 + 0 = **3**. She is
offered the Time Post Office first and the Thinking Café after it.

The working is shown in the developer view as `rank_working`.

### 9.5 Rules for every game
- No scores, lives, timers or red marks, and the banned-word rules apply in English and Hindi.
- English targets use the English voice of her chosen coach and tone.
- Hint, Hear it, Hear it slowly, Try again and Skip are always there; after two tries she is offered "Let's move on".
- Every game goes Notice → Discover → Understand → Say it.
- It works at 320 px, with 48 px touch targets, using the keyboard, and with reduced motion respected.

### 9.6 Checking a spoken round (`POST /api/games/check`)
- The target is read from the server, never from the browser, and the audio stays in memory.
- Grammar rounds need the corrected words in order, so "father work" never passes for "father works".
- Idea rounds need 60% of the content words.
- Open rounds are judged by the model against the real question, with a phrase check as fallback.
- If nothing was heard, the app says "I didn't catch that."

### 9.7 Order and lifetime
- Up to 3 games per recording (`max_games`), highest rank first, played one after another.
- A new recording drops every unplayed game from earlier recordings.
- An unplayed game from her latest recording can appear on "Meet your coach" as "A game for you".
- Game rows live in their own table, so they never enter the progress comparison.

---

## 10. Configuration

### `.env` (next to `package.json`; ignored by git)

| Variable | Default | Use |
| --- | --- | --- |
| `SARVAM_API_KEY` | none | Speech-to-text, the feedback model and voices. Required |
| `GEMINI_API_KEY` | none | Optional second feedback model, used if Sarvam's fails |
| `SARVAM_LLM_MODEL` | `sarvam-105b` | Feedback model |
| `SARVAM_STT_LANGUAGE` | `hi-IN` | Speech-to-text language |
| `FILLER_PASS` | on | `0` turns off the background filler pass (saves one speech-to-text call) |
| `CROSS_CHECK` | off | `1` turns on the slower two-engine check with local Whisper (its settings are in `.env.example`) |
| `DIDI_DB`, `PORT`, `HOST` | `data/didi.db`, 8787, 127.0.0.1 | Storage and server address |

### `backend/config/` (all untested assumptions; edit freely)

| File | Holds |
| --- | --- |
| `thresholds.json` | Pause 500 ms, long pause 2 s, long initial silence 4 s, slow speech 60 wpm, VAD settings, Beta prior, similarity 0.8, recording memory 30 min |
| `normalisation.json` | Lower and upper bound per feature |
| `pattern_weights.json` | Weights of the six support indices |
| `practice.json` | Which practice idea is chosen, and when |
| `games.json` | Game titles, reasons, `max_games`, readiness, filler and speed thresholds |
| `indian_english.json` | Phrases that are never "fixed" |
| `llm_eval_weights.json` | Weights for comparing feedback models |

---

## 11. API

All routes are on the backend and check the page's origin. Learners are told apart by the `X-Learner-Id` and
`X-Session-Id` headers.

| Route | Purpose |
| --- | --- |
| `GET /health` | Which keys, engines and models are available |
| `WS /stream` | Live speech-to-text relay. Also keeps the audio and words, and starts feedback when it ends |
| `POST /transcribe` | One-off transcription of a WAV (used by "Say it with me") |
| `POST /reconcile`, `DELETE /reconcile` | Fallback upload of the recording; forget recordings |
| `POST /api/analyse` | Full analysis of a recording (stream id or upload id), a typed demo, or plain words |
| `GET`, `DELETE /api/attempts/{id}` | Read or delete one attempt (with its comparisons and games) |
| `DELETE /api/learner` | Delete everything for this learner |
| `GET /api/progression/{learner_id}` | Progression over her attempts |
| `POST /api/interaction-events` | Button presses (retry, hints, strategies) |
| `POST /api/tts` | Speak one stored card or game segment, in its own language |
| `GET /api/games/next` | The next game from a recording, or her latest |
| `POST /api/games` | Game content (built once, then reused) |
| `POST /api/games/{id}/status` | later, playing, done or skipped |
| `POST /api/games/check` | Check one spoken game round |

---

## 12. Project structure

| Path | Holds |
| --- | --- |
| `src/App.jsx`, `src/components/` | Screens: coach picker, Meet your coach, recording, review, feedback cards, full answer, dashboard |
| `src/games/` | `GameShell.jsx` (the four steps, recorder, voice, hints) and one scene per game |
| `src/services/` | Transcription session and providers, backend calls, opt-in recordings (IndexedDB) |
| `src/utils/` | Voice playback by segment, `getFeedback` (Phase 1 wording rules) |
| `src/data/` | Coaches, tones, voices, audio manifest, demo transcripts |
| `backend/app.py` | Every route, the stream relay and background preparation |
| `backend/transcription/` | Sarvam and Whisper engines, reconciliation |
| `backend/analysis/` | Tokens, speech maths, modules 1 to 6, guard, patterns, compare, practice, games, segments |
| `backend/llm/` | Providers, prompt and response schema |
| `backend/config/` | Thresholds and weights |
| `backend/tests/` | 113 Python tests |
| `test/` | 45 Node tests |
| `eval/` | Model and transcription evaluation |
| `whisper_service/engine.py` | Local Whisper, used only when `CROSS_CHECK=1` |
| `CHECKLIST.md` | Status of every required parameter |

---

## 13. Privacy, data and cost

| Service | Receives |
| --- | --- |
| Sarvam | Her audio (speech-to-text, "Say it with me", game rounds); her transcript and summaries of earlier attempts (feedback model); card text (voice) |
| Gemini (only if a key is set) | The same text, never audio, and only when Sarvam's model fails |

Voice detection and spaCy run on the machine running the backend.

**What is kept:**
- **Audio:** in memory for 30 minutes at most, never written to disk. It is kept in the browser only if she
  opts in.
- **Text and numbers:** transcripts, measurements, feedback shown, button presses, comparisons and game rounds
  are kept in `data/didi.db` (ignored by git) until deleted.

**Deleting:**
- "Delete my attempt" removes one attempt with its comparisons, games and kept audio.
- "Delete all my recordings" removes everything for her learner ID.
- To start as a brand-new learner, also clear site data in the browser.
- To clear every learner, stop the backend and delete or empty `data/didi.db`.

**Cost (estimates before GST, from Sarvam's published prices):**
- Speech-to-text: about ₹0.49 a minute, for the live stream plus two REST passes. That is roughly ₹0.70 to
  ₹0.75 per 30-second answer, or about ₹0.25 less with `FILLER_PASS=0`.
- Feedback model: about ₹0.10 per attempt; game content and open-answer checks add small calls.
- Voice: one request per spoken part, cached.

---

## 14. Testing and evaluation

| What | How |
| --- | --- |
| Every formula, guard rule, game rule, endpoint and ownership check | `python -m pytest backend\tests -q` (113 tests, stand-in models) |
| Transcription session, voice fallback per language, opt-in storage | `npm test` (45 tests) |
| Screens | Headless Chromium at 320, 375, 768 and 1280 px with a simulated microphone and stand-in Sarvam: no sideways scrolling, 48 px targets, every game played to its Discover step, full flows for feedback, games and the retry popup |
| Feedback model quality | Annotate 6 to 10 transcripts as in `eval/annotations.example.json`, then `python -m eval.llm_eval eval\annotations.json`: grammar and boundary F1, false-correction rate, valid JSON, latency |
| Transcription quality | Put WAVs and typed references in `eval/recordings/`, start `npm run whisper`, then `npm run evaluate`: WER, CER, filler and code-switch preservation for Sarvam, Whisper and the reconciled text |

Tests with stand-in models prove the logic only. They say nothing about accuracy on real Hinglish.

---

## 15. Known limitations

- **Not formally measured:** the accuracy of the feedback model on Hinglish, Sarvam versus Whisper, and the
  end-to-end time on a phone. The app has been used with real Sarvam on the developer's laptop; the evaluation
  tables are still empty because no annotated recordings exist yet.
- **The model decides what counts as a slip.** If it misses one, the game for it is not offered. Lost and Found
  also checks the thought map as a second source.
- **30-second answers are noisy.** A small change between two attempts may not be real progress.
- **Unavailable:** hint dependency and knowledge transfer (no hints in the main answer, one exercise).
- **Partial:** response latency (from recording start) and Hindi sentence structure (counts only).
- **Optional install:** without sentence-transformers, "Hindi idea now said in English" uses the model's check
  plus code checks only.
- **One machine:** there is no login and the server is meant to run on your own machine; SQLite is for one
  machine.
- `CHECKLIST.md` lists the status of every required parameter.
