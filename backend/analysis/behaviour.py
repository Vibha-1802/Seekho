"""Module 5: observable behaviour with evidence. No emotion or personality claims."""
import re

from .tokens import span_info

NOT_ENGLISH = re.compile(r"(english|इंग्लिश|अंग्रेज़ी|अंग्रेजी)\s*(nahi|nahin|नहीं)\s*(aati|आती|aata|आता)", re.I)
EVENT_SIGNALS = {
    "abandoned_sentence": ("abandoned_sentence", "She may have changed what she wanted to say.", ["time ran out", "a transcription gap"]),
    "not_know_english": ("explicit_not_know_english", "She said she does not know English.", ["politeness", "a set phrase"]),
    "self_correction": ("self_correction", "She noticed and changed her own words.", ["a restart for another reason"]),
    "help_request": ("asked_for_help", "She asked for help.", ["a rhetorical question"]),
    "apology": ("apology", "She apologised.", ["ordinary politeness"]),
    "harder_exercise_request": ("asked_for_harder", "She asked for harder practice.", []),
}


def analyse(tokens, events, pauses, speech, speaking_rate, sentences, history_rates, app_events, thresholds, transcript):
    found, unavailable = [], []

    def add(signal, evidence, count, timestamp, meaning, alternatives, source, reliability):
        found.append({"signal": signal, "evidence": evidence, "count": count, "timestamp_s": timestamp,
                      "possible_interpretation": meaning, "alternative_explanations": alternatives,
                      "source": source, "reliability": reliability})

    if speech:
        if speech[0][0] >= thresholds["long_initial_silence_s"]:
            add("long_initial_silence", f"{speech[0][0]:.1f}s before speaking", 1, 0.0, "Took time before starting.",
                ["reading the question", "background noise", "microphone delay"], "audio", "medium")
        long = [p for p in pauses if p["duration"] >= thresholds["long_pause_s"]]
        if long:
            add("long_pause", f"{len(long)} pauses over {thresholds['long_pause_s']}s", len(long), long[0]["start"],
                "May have been planning.", ["thinking about content", "interruption"], "audio", "medium")
    elif speech is None:
        unavailable += ["long_initial_silence", "very_slow_speech"]

    run_english = run_hindi = 0
    needed = thresholds["sudden_switch_run"]
    for t in [t for t in tokens if t["lang"] in ("english", "hindi")]:
        if t["lang"] == "english":
            run_english, run_hindi = (run_english + 1 if not run_hindi else 1), 0
        else:
            run_hindi += 1
            if run_hindi == needed and run_english >= needed:
                add("sudden_switch_to_hindi", f"{needed}+ Hindi words after {needed}+ English words", 1,
                    t["start_ms"] and t["start_ms"] / 1000, "Switched to continue the idea.",
                    ["natural Hinglish", "a topic easier to say in Hindi"], "transcript", "medium")

    rate = speaking_rate.get("value")
    if rate is not None:
        own = sum(history_rates) / len(history_rates) if len(history_rates) >= 3 else None
        limit = own * 0.7 if own else thresholds["very_slow_wpm"]
        if rate < limit:
            add("very_slow_speech", f"{rate:.0f} words/min against {limit:.0f} ({'own history' if own else 'default'})",
                1, None, "Spoke slowly this time.", ["careful speaking", "her usual pace"], "audio + transcript", "low")

    by_type = {}
    for e in events:
        info = span_info(tokens, e["quote"])
        if info["token_span"] is not None:
            by_type.setdefault(e["type"], []).append({**e, **info})
    said = NOT_ENGLISH.search(transcript)
    if said and "not_know_english" not in by_type:
        by_type["not_know_english"] = [{"quote": said.group(0), "start_ms": None}]
    for kind, items in by_type.items():
        if kind not in EVENT_SIGNALS:
            continue
        signal, meaning, alternatives = EVENT_SIGNALS[kind]
        if kind == "apology" and len(items) < thresholds["repeated_apologies"]:
            continue
        signal = "repeated_apologies" if kind == "apology" else signal
        start = items[0]["start_ms"]
        add(signal, "; ".join(i["quote"] for i in items), len(items), None if start is None else start / 1000,
            meaning, alternatives, "explicit statement" if kind in ("not_know_english", "help_request",
                                                                    "harder_exercise_request", "apology") else "transcript",
            "medium")
    restarts = len(by_type.get("false_start", []))
    if restarts >= thresholds["frequent_restarts"]:
        add("frequent_restarts", f"{restarts} false starts", restarts, None, "Restarted while building sentences.",
            ["refining wording", "transcription of repeats"], "transcript", "low")

    types = {e["type"] for e in app_events}
    if "exercise_completed" in types:
        if not types & {"hint_delivered", "hint_requested"}:
            add("completed_without_assistance", "completed with no hint events", 1, None,
                "Finished this answer on her own.", ["no hint was offered"], "app event", "medium")
    else:
        unavailable.append("completed_without_assistance")
    if "hint_requested" in types:
        add("asked_for_help", "hint requested in the app", 1, None, "Asked for a hint.", [], "app event", "high")
    observed = {f["signal"] for f in found}
    for signal in ("asked_for_help", "asked_for_harder", "repeated_apologies", "explicit_not_know_english"):
        if signal not in observed:
            unavailable.append(signal)
    return {"observations": found, "not_observed_or_unavailable": sorted(set(unavailable)),
            "note": "Observations only. A pause or slow speech does not show how she felt."}
