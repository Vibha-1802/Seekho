# Didi: a judgment-free English speaking coach (Phase 1)

The character system for Seekho's speaking coach: five coaches, three tones,
four avatar expressions, read-aloud preview and a chat preview. Sample lines are mock
data. There is no voice recording, speech analysis, backend or login.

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

## How it fits together

| Path | What it holds |
| --- | --- |
| `src/data/characters.json` | All character text, tones, colours, voice settings, avatar setting, demo message, blocked words |
| `src/utils/getFeedback.js` | `getFeedback(characterId, tone, baseMessage)` |
| `src/utils/speak.js` | Plays the local clips |
| `src/data/voices.json`, `scripts/` | Voice settings and audio generation |
| `src/context/CoachContext.jsx` | Selected character and tone |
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

## Asset licenses

| Asset | Use | License |
| --- | --- | --- |
| Placeholder avatars (`PlaceholderAvatar.jsx`) and navigation icons | Drawn for this project | Project's own; no third-party art |
| [Baloo 2](https://fontsource.org/fonts/baloo-2) via `@fontsource/baloo-2` | Headings | SIL Open Font License 1.1 |
| React, React DOM | App | MIT |
| Vite, @vitejs/plugin-react | Build tools | MIT |

No DiceBear, Open Peeps, LottieFiles or AI-generated art is included yet. Check
and record the license of each file before adding it.
