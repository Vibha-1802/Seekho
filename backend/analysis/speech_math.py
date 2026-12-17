"""Module 2. Arithmetic only; the LLM never produces these numbers."""
import statistics

from .common import metric, missing, num, ratio
from .tokens import lexical, span_info

AUDIO, TEXT, BOTH = "audio (measured)", "transcript", "audio + transcript"
NO_AUDIO = "no audio for this attempt"


def language_runs(tokens):
    """en/hi transitions. Other classes neither create nor break a switch."""
    core = [t for t in tokens if t["lang"] in ("english", "hindi")]
    return [(a, b) for a, b in zip(core, core[1:]) if a["lang"] != b["lang"]]


def pause_list(speech, duration, threshold, tokens, sentences):
    internal = [(a_end, b_start) for (_, a_end), (b_start, _) in zip(speech, speech[1:]) if b_start - a_end >= threshold]
    ends = {s["end"] for s in sentences}
    out = []
    for start, end in internal:
        before = [t for t in tokens if t["end_ms"] is not None and t["end_ms"] / 1000 <= start + 0.25]
        after = [t for t in tokens if t["start_ms"] is not None and t["start_ms"] / 1000 >= end - 0.25]
        prev, nxt = (before[-1] if before else None), (after[0] if after else None)
        # Fillers belong to neither language, so compare the words around them.
        left = next((t for t in reversed(before) if not t["filler"]), None)
        right = next((t for t in after if not t["filler"]), None)
        known = bool(left and right and {left["lang"], right["lang"]} <= {"english", "hindi"})
        placement = None
        if prev and sentences:
            placement = "between_sentences" if prev["i"] in ends else "within_sentence"
        out.append({"start": round(start, 3), "end": round(end, 3), "duration": round(end - start, 3),
                    "previous_word": prev and prev["text"], "next_word": nxt and nxt["text"],
                    "previous_i": prev and prev["i"],
                    "switch_after": (left["lang"] != right["lang"]) if known else None, "placement": placement})
    return out


def continuity(speech, threshold):
    segments = []
    for start, end in speech:
        if segments and start - segments[-1][1] < threshold:
            segments[-1][1] = end
        else:
            segments.append([start, end])
    lengths = [round(e - s, 3) for s, e in segments]
    return lengths


def immediate_restarts(tokens):
    """A word or two-word phrase said again at once."""
    words = lexical(tokens)
    keys = [t["key"] for t in words]
    found = []
    i = 0
    while i < len(keys):
        if keys[i + 1:i + 2] == keys[i:i + 1]:
            found.append(words[i]["text"])
            i += 1
        elif len(keys[i:i + 2]) == 2 and keys[i + 2:i + 4] == keys[i:i + 2]:
            found.append(f"{words[i]['text']} {words[i + 1]['text']}")
            i += 2
        else:
            i += 1
    return found


def analyse(tokens, speech, duration, sentences, events, disputed_fillers, thresholds):
    """speech: [(start_s, end_s)] or None when there is no audio."""
    words = lexical(tokens)
    n = len(words)
    m = {}
    has_audio = speech is not None and bool(duration)
    threshold = thresholds["pause_ms"] / 1000
    pauses, timeline = [], None

    if has_audio:
        t = duration
        s = sum(e - b for b, e in speech)
        gaps, cursor = [], 0.0
        for start, end in speech:
            gaps.append(start - cursor)
            cursor = end
        gaps.append(t - cursor)
        q = sum(gaps)
        assert abs(s + q - t) < 0.01, "speech + non-speech must equal duration"
        pauses = pause_list(speech, t, threshold, tokens, sentences)
        durations = [p["duration"] for p in pauses]
        first = speech[0][0] if speech else None
        stretches = " + ".join(f"({num(b)} − {num(a)})" for a, b in speech) or "no speech"
        m["total_duration"] = metric(t, "s", "audio length", AUDIO, working=f"T = {num(t)} s of audio")
        m["speech_duration"] = metric(s, "s", "Silero VAD", AUDIO,
                                      working=f"S = sum of {len(speech)} speech stretches = {stretches} = {num(s)}")
        m["non_speech_duration"] = metric(q, "s", "T - S", AUDIO, working=f"Q = {num(t)} − {num(s)} = {num(q)}")
        m["speaking_rate"] = ratio(n, t if n else 0, "words/min", "60*N/T", BOTH, 60)
        m["articulation_rate"] = ratio(n, s if n else 0, "words/min", "60*N/S (word based)", BOTH, 60)
        m["speech_occupancy"] = ratio(s, t, "%", "100*S/T", AUDIO, 100)
        m["non_speech_percentage"] = ratio(q, t, "%", "100*Q/T", AUDIO, 100)
        m["speech_to_silence"] = ratio(s, q, "ratio", "S/Q", AUDIO)
        listed = ", ".join(f"{num(p['start'])}–{num(p['end'])} ({num(p['duration'])} s)" for p in pauses) or "none"
        m["silent_pauses"] = metric(len(pauses), "pauses", f"internal gaps >= {thresholds['pause_ms']}ms", AUDIO,
                                    working=f"P = gaps of at least {num(threshold)} s between speech: {listed}")
        m["pause_frequency"] = ratio(len(pauses), t, "per min", "60*P/T", AUDIO, 60)
        for name, fn, label in (("pause_mean", statistics.fmean, "mean"), ("pause_max", max, "max"),
                                ("pause_std", statistics.pstdev, "population standard deviation")):
            m[name] = (metric(fn(durations), "s", f"{label} of pause durations", AUDIO,
                              working=f"{label} of [{', '.join(num(d) for d in durations)}] = {num(fn(durations))}") if durations
                       else missing("s", label, AUDIO, "no internal pauses"))
        m["leading_silence"] = metric(first, "s", "start to first speech", AUDIO, working=f"first speech at {num(first)} s") if speech else missing("s", "VAD", AUDIO, "no speech")
        m["trailing_silence"] = metric(t - speech[-1][1], "s", "last speech to end", AUDIO,
                                       working=f"{num(t)} − {num(speech[-1][1])} = {num(t - speech[-1][1])}") if speech else missing("s", "VAD", AUDIO, "no speech")
        m["response_latency"] = (metric(first, "s", "recording-onset latency (not question-response)", AUDIO,
                                        working=f"first speech starts at {num(first)} s" if speech else None)
                                 if speech else missing("s", "VAD", AUDIO, "no speech"))
        lengths = continuity(speech, threshold)
        m["speech_continuity"] = {**metric(len(lengths), "segments", "speech merged across gaps under the pause threshold", AUDIO),
                                  "mean_s": round(statistics.fmean(lengths), 3) if lengths else None,
                                  "longest_s": max(lengths) if lengths else None, "distribution_s": lengths}
        placed = [p for p in pauses if p["placement"]]
        m["pause_placement"] = ({**metric(sum(p["placement"] == "within_sentence" for p in placed), "pauses within sentences",
                                          "word times against sentence boundaries", BOTH, denominator=len(placed)),
                                 "between_sentences": sum(p["placement"] == "between_sentences" for p in placed)}
                                if placed else missing("pauses", "placement", BOTH, "needs word times and sentence boundaries"))
        if not speech and n:  # words were transcribed, so zero speech is not a real measurement
            for name in ("speech_duration", "non_speech_duration", "speaking_rate", "articulation_rate", "speech_occupancy",
                         "non_speech_percentage", "speech_to_silence", "silent_pauses", "pause_frequency",
                         "speech_continuity"):
                m[name] = missing(m[name]["unit"], m[name]["method"], AUDIO, "voice detection found no speech")
        timeline = {"duration": t, "speech": [[round(a, 3), round(b, 3)] for a, b in speech], "pauses": pauses,
                    "switches": [b["start_ms"] / 1000 for _, b in language_runs(tokens) if b["start_ms"] is not None]}
    else:
        for name in ("total_duration", "speech_duration", "non_speech_duration", "speaking_rate", "articulation_rate",
                     "speech_occupancy", "non_speech_percentage", "speech_to_silence", "silent_pauses", "pause_frequency",
                     "pause_mean", "pause_max", "pause_std", "leading_silence", "trailing_silence", "response_latency",
                     "speech_continuity", "pause_placement"):
            m[name] = missing("", "needs audio", AUDIO, NO_AUDIO)

    fillers = [t for t in tokens if t["filler"] and not t["uncertain"]]
    m["filled_pauses"] = {**metric(len(fillers), "fillers", "umm, uh, ah, erm, hmm confirmed in transcript", TEXT,
                                   working=f"F = {len(fillers)}: {', '.join(t['text'] for t in fillers) or 'none'}"),
                          "uncertain": disputed_fillers}
    m["filler_frequency"] = (ratio(len(fillers), duration, "per min", "60*F/T (confirmed only)", BOTH, 60)
                             if has_audio else missing("per min", "60*F/T", BOTH, NO_AUDIO))

    labelled = [t for t in words if t["lang"] != "unknown"]
    english = sum(t["lang"] == "english" for t in words)
    hindi = sum(t["lang"] == "hindi" for t in words)
    for name, count, label in (("english_ratio", english, "100*E/N"), ("hindi_ratio", hindi, "100*H/N"),
                               ("unclassified_ratio", n - english - hindi, "100*U/N")):
        if n and len(labelled) < n:
            m[name] = missing("%", label, TEXT, "some words have no language label (needs the LLM)")
        else:
            m[name] = ratio(count, n, "%", label, TEXT, 100)
    switches = language_runs(tokens)
    unlabelled = len(labelled) < n
    m["switches"] = (missing("switches", "C", TEXT, "language labels incomplete") if unlabelled or not n
                     else metric(len(switches), "switches", "English-Hindi transitions, skipping other classes", TEXT,
                                 working=f"C = {len(switches)}: " + ("; ".join(f"{a['text']} → {b['text']}" for a, b in switches) or "none")))
    m["switching_frequency"] = (ratio(len(switches), duration, "per min", "60*C/T", BOTH, 60)
                                if has_audio and n and not unlabelled
                                else missing("per min", "60*C/T", BOTH, NO_AUDIO if not has_audio else "language labels incomplete"))

    def evidence(kind):
        found = []
        for e in events:
            if e["type"] != kind:
                continue
            info = span_info(tokens, e["quote"])
            if info["token_span"] is None:
                continue  # no evidence in the transcript
            near = info["start_ms"] is not None and any(
                -0.3 <= info["start_ms"] / 1000 - p["end"] <= 1.5 for p in pauses)
            found.append({**e, **info, "pause_nearby": near if has_audio else None})
        return found

    corrections = evidence("self_correction")
    starts = evidence("false_start")
    restarts = immediate_restarts(tokens)
    m["self_corrections"] = {**metric(len(corrections), "events", "LLM event with transcript quote; pause nearby noted", BOTH),
                             "events": corrections}
    m["false_starts"] = {**metric(len(starts) + len(restarts), "events", "LLM false starts plus immediate restarts", BOTH),
                         "events": starts, "immediate_restarts": restarts}
    inputs = {"N (words, no fillers)": n, "E (English)": english, "H (Hindi)": hindi, "U (other)": n - english - hindi,
              "F (confirmed fillers)": len(fillers), "C (switches)": None if unlabelled or not n else len(switches)}
    if has_audio:
        inputs = {"T (s)": round(duration, 3), "S (s)": round(sum(e - b for b, e in speech), 3),
                  "Q (s)": round(duration - sum(e - b for b, e in speech), 3), "P (pauses)": len(pauses), **inputs}
    return {"metrics": m, "pauses": pauses, "timeline": timeline, "inputs": inputs,
            "note": "Faster speech or fewer pauses is not automatically better."}
