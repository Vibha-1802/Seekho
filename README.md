# Didi: a judgment-free English speaking coach (Phase 1)

The character system for Seekho's speaking coach: five coaches, three tones,
four avatar expressions, read-aloud preview and a chat preview. Sample lines are mock
data.

Phase 2, step 1 adds recording a 30-second answer to "Tell me about yourself"
with a live transcript. There is no feedback, analysis or login yet.

## Setup

You need Node.js 20.19 or newer (22.12 or newer on the 22 line).

    npm install
    npm run dev       # open the address it prints
    npm test          # checks the feedback and safety rules
    npm run build     # production files in dist/
    npm run preview   # serve the production build

To try it on a phone on the same Wi-Fi: `npm run dev -- --host`.

## Character voices (Sarvam AI)

Voices are generated once with Sarvam's Bulbul model and played from
`public/audio/`. The app never calls Sarvam, and needs no key to run.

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

## Recording and live transcription (Phase 2, step 1)

Flow: pick a coach, "Meet your coach", prompt, record, review.

### Keys

In `.env` (never in `.env.example`, which is committed):

| Variable | Needed for |
| --- | --- |
| `SARVAM_API_KEY` | Live transcription (primary), and voice generation |
| `OPENAI_API_KEY` | Optional. Whisper and "Compare both". OpenAI charges for it |

Optional: `PORT` (8787), `SARVAM_STT_LANGUAGE` (`hi-IN`), `WHISPER_MODEL`
(`whisper-1`), `WHISPER_LANGUAGE` (`hi`), `VITE_TRANSCRIPTION_PROVIDER`
(`sarvam`, `whisper` or `compare`).

### Run

Two terminals:

    npm run server    # holds the keys, port 8787
    npm run dev       # the app; passes /health, /transcribe, /stream to the server

Or `npm start` to build and serve everything from port 8787.

Add the new coach question clips (5 files, uses a little Sarvam credit):

    npm run audio:generate -- --approved

### Test on an Android phone

Browsers only allow the microphone on https or localhost, so a Wi-Fi address
will not work. Connect the phone by USB with USB debugging on, open
`chrome://inspect` in Chrome on the computer, add port forwarding
`5173 -> localhost:5173`, then open `http://localhost:5173` on the phone.

### Developer panel

Add `?debug=1` to the address: provider choice (Sarvam, Whisper, Compare both),
timings, errors and the structured transcript. `?provider=compare` also works.

### How transcription works

- **Sarvam (primary):** `saaras:v4`, `codemix`, over the realtime WebSocket.
  Partial words show lighter and darken when confirmed.
- **Whisper (secondary):** 4s steps with 1s overlap, joined by word time.
- **Fallback:** if the live provider fails, the other one (if it has a key) is
  given all the audio so far. If there is still no text, the full recording is
  sent to `POST /transcribe`. The review screen also offers a retry.
- **Privacy:** audio is held in memory and never written to disk or logged. It
  goes to Sarvam, and to OpenAI only if Whisper is used; their retention rules
  apply. Leaving the screen or "Delete my recording" discards the app's copy.

### Latency

Not yet measured against the real services. `?debug=1` shows session open,
first words, per-chunk and finalising times; record them here.

| Provider | Expected from the design |
| --- | --- |
| Sarvam stream | Partial words while speaking. After Done, waits up to 4s for the last sentence |
| Whisper | First words after at least 4s, then about every 4s, plus request time |

### Assumptions and limits

- Sarvam's stream gives times per sentence, not per word, so `words` is empty
  for live transcripts. Pause analysis later needs word times from
  `POST /transcribe`.
- Codemix applies to confirmed text; lighter partial words may look different.
- The coach's question is the same in every tone.
- OpenAI has deprecated `whisper-1` (removal announced for 26 February 2027).
  Replacement models return no timestamps.
- The server is meant for local demos. It has no login or rate limiting, so do
  not put it on the public internet with your keys.

## How it fits together

| Path | What it holds |
| --- | --- |
| `src/data/characters.json` | All character text, tones, colours, voice settings, avatar setting, demo message, blocked words |
| `src/utils/getFeedback.js` | `getFeedback(characterId, tone, baseMessage)` |
| `src/utils/speak.js` | Plays the local clips |
| `src/data/voices.json`, `scripts/` | Voice settings and audio generation |
| `src/context/CoachContext.jsx` | Selected character and tone |
| `server/` | Express and WebSocket proxy |
| `src/services/` | Recorder and transcription providers |
| `src/metrics/index.js` | Empty metric registry for later |
| `src/components/` | Screens and controls |

Interface labels (headings, button names) are in the components.

### getFeedback

Returns `{ praise, tryText, closer, text }`.

1. The base message is split into a strength (what comes before the fix) and
   one fix, written as `Try 'better' instead of 'yours'`.
2. The character and tone supply the opening, the "try" wording and the close.
3. The strength always comes first. Extra fixes are dropped.
4. Sentences with a blocked word or a score are dropped. If no strength is
   left, the character's `defaultStrength` is used.

A correction written in any other form is not picked up as a fix. Phase 2
should pass the fix as structured data instead of a sentence.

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
- There is no browser-voice fallback.
- The character screen shows the greeting and the tip. The other expression
  sample lines remain in `characters.json` but are not shown.

## Checked

In headless Chromium at 320, 375, 700, 768 and 1280px: no sideways page scroll
and no button smaller than 48px. Playback, stop and switching were
tested with the generated Sarvam clips. It has not been tried on a real phone.

Phase 2 was checked at 375, 768 and 1280px with a simulated microphone and
stand-in Sarvam and OpenAI servers. It has not been run against the real
speech-to-text services, with real speech, or on a phone.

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
