# Didi: a judgment-free English speaking coach (Phase 1)

The character system for Seekho's speaking coach: six coaches, three tones,
four expressions, read-aloud preview and a chat preview. Sample lines are mock
data. There is no voice recording, speech analysis, backend or login.

## Setup

You need Node.js 20.19 or newer (22.12 or newer on the 22 line).

    npm install
    npm run dev       # open the address it prints
    npm test          # checks the feedback and safety rules
    npm run build     # production files in dist/
    npm run preview   # serve the production build

To try it on a phone on the same Wi-Fi: `npm run dev -- --host`.

## How it fits together

| Path | What it holds |
| --- | --- |
| `src/data/characters.json` | All character text, tones, colours, voice settings, avatar setting, demo message, blocked words |
| `src/utils/getFeedback.js` | `getFeedback(characterId, tone, baseMessage)` |
| `src/utils/speak.js` | Web Speech API preview |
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
- Read-aloud voices come from the learner's device. The app prefers an Indian
  English voice and guesses male or female from the voice's name, so some
  devices may give Bhaiya or Bruno a female voice. Pitch and rate still differ.
  Hindi words in Roman script may be pronounced oddly.

## Checked

In headless Chromium at 320, 375, 700, 768 and 1280px: no sideways page scroll
and no button smaller than 48px. Speech was checked by recording what was sent
to the browser, not by listening. It has not been tried on a real phone.

## Asset licenses

| Asset | Use | License |
| --- | --- | --- |
| Placeholder avatars (`PlaceholderAvatar.jsx`) and navigation icons | Drawn for this project | Project's own; no third-party art |
| [Baloo 2](https://fontsource.org/fonts/baloo-2) via `@fontsource/baloo-2` | Headings | SIL Open Font License 1.1 |
| React, React DOM | App | MIT |
| Vite, @vitejs/plugin-react | Build tools | MIT |

No DiceBear, Open Peeps, LottieFiles or AI-generated art is included yet. Check
and record the license of each file before adding it.
