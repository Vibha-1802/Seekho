"""Runs every module for one attempt. One failing module never stops the rest."""
import asyncio
import time
import uuid

from .. import audio
from ..llm.providers import analyse_with_fallback
from ..settings import config
from . import (behaviour, compare, feedback, games, guard, hinglish, linguistic, nlp, patterns, practice, progression, segments,
               semantic, speech_math)
from .embeddings import similarity as embedding_similarity
from .common import metric, missing
from .tokens import build, mark_context_fillers

LLM_FIELDS_LEARNER = ("strength_line", "one_fix", "upgraded_answer")
SMALL_WORDS = {"the", "and", "a", "an", "is", "am", "are", "to", "in", "of", "my", "i", "me", "it", "for", "on", "at",
               "was", "with", "that", "this", "so", "but", "or", "be", "you", "your", "he", "she", "we", "they", "um", "uh"}


def repeated_words(tokens):
    """Content words she said three or more times, for gap-fill alternatives."""
    counts = {}
    for t in tokens:
        if t["script"] == "latin" and not t["filler"] and len(t["key"]) > 2 and t["key"] not in SMALL_WORDS:
            counts[t["key"]] = counts.get(t["key"], 0) + 1
    return sorted((w for w, c in counts.items() if c >= 3), key=lambda w: -counts[w])


class Timer:
    def __init__(self):
        self.times, self.errors = {}, {}

    def run(self, name, fn, fallback):
        started = time.perf_counter()
        try:
            return fn()
        except Exception as problem:
            self.errors[name] = str(problem)
            print(f"Module {name} failed: {problem}")
            return fallback
        finally:
            self.times[name] = round((time.perf_counter() - started) * 1000, 1)


async def analyse(record, store, learner, providers, *, answers=None, confirmed=None, choice="auto",
                  exercise="tell-me-about-yourself", similarity=None, character=None, tone=None, session=None):
    """record: {transcription, wav or None, speech (cached VAD)}."""
    thresholds = config("thresholds")
    timer = Timer()
    transcription = record["transcription"]
    tokens, disputed, confirmed_text = build(transcription, answers, confirmed)
    transcript = confirmed_text or transcription["reconciled_transcript"]
    attempt_id = record.setdefault("attempt_id", str(uuid.uuid4()))
    history = store.history(learner, exclude=attempt_id)

    async def vad():
        if record.get("wav") is None or "speech" in record:
            return
        started = time.perf_counter()
        try:  # audio measurements never change when the transcript is edited
            def work():
                samples = audio.decode(record["wav"])
                return audio.speech_intervals(samples, thresholds), samples.size / audio.RATE
            record["speech"], record["duration"] = await asyncio.to_thread(work)
        except Exception as problem:
            timer.errors["vad"] = str(problem)
            print(f"VAD failed: {problem}")
        timer.times["vad"] = round((time.perf_counter() - started) * 1000, 1)

    evidence = timer.run("nlp_evidence", lambda: nlp.evidence(tokens, thresholds),
                         {"tokens": [], "immediate_restarts": [], "spacy_agreement_candidates": [], "repeated_ngrams": {}})
    past = progression.history_for_llm(history)

    async def language_model():
        if not tokens or not providers:
            return None, []
        started = time.perf_counter()
        data = {**evidence, "history": past, "repeated_words": repeated_words(tokens)}
        chosen, runs = await analyse_with_fallback(providers, choice, transcript, data)
        if chosen:
            raw = chosen["analysis"].model_dump()
            banned = guard.unsafe(" . ".join(guard.learner_text(raw)), transcript)
            if banned:  # ask once more before falling back to safe defaults
                retry, more = await analyse_with_fallback(
                    providers, chosen["provider"], transcript, data,
                    f"Your learner-facing text used {', '.join(banned)}. Rewrite it without those words.")
                runs += more
                chosen = retry or chosen
        timer.times["llm"] = round((time.perf_counter() - started) * 1000, 1)
        return chosen, runs

    (chosen, runs), _ = await asyncio.gather(language_model(), vad())
    llm, guard_log = None, []
    if chosen:
        llm, guard_log = timer.run("guard", lambda: guard.apply(chosen["analysis"].model_dump(), tokens, transcript),
                                   (None, [{"target": "all", "action": "dropped", "reason": "guard failed"}]))
    if llm:
        by_index = {label["i"]: label for label in llm["token_labels"]}
        for t in tokens:
            label = by_index.get(t["i"])
            if label and not t["filler"]:
                t["lang"], t["pos"] = label["lang"], label["pos"]
    sentences = [s for s in (llm or {}).get("sentences", []) if 0 <= s["start"] <= s["end"] < len(tokens)]
    events = (llm or {}).get("events", [])
    context_fillers = mark_context_fillers(tokens, events)
    speech, duration = record.get("speech"), record.get("duration")

    empty_math = {"metrics": {}, "pauses": [], "timeline": None}
    math = timer.run("speech_math", lambda: speech_math.analyse(tokens, speech, duration, sentences, events, disputed, thresholds), empty_math)
    verbatim = record.get("verbatim")
    math["metrics"]["filler_evidence_verbatim"] = (
        metric(verbatim["count"], "fillers", "um/uh/hmm in a background Sarvam verbatim pass (evidence only; F is unchanged)",
               "audio", working=f"{verbatim['count']}: {', '.join(verbatim['words']) or 'none'}") if verbatim
        else missing("fillers", "background Sarvam verbatim pass", "audio",
                     record.get("verbatim_reason") or "no audio, or the pass is off"))
    math["metrics"]["context_fillers"] = metric(len(context_fillers), "fillers",
                                                "like/actually/basically/you know/matlab quoted by the LLM as fillers in context",
                                                "transcript + LLM", working=", ".join(context_fillers) or "none")
    labelled = bool(tokens) and all(t["lang"] != "unknown" for t in tokens)
    english = timer.run("linguistic", lambda: linguistic.analyse(
        tokens, llm, sentences, events, set(past.get("concept_ids", [])), evidence,
        transcription["cross_verified"], thresholds), {"patterns": [], "vocabulary": {"ttr": {"value": None}}})
    mix = timer.run("hinglish", lambda: hinglish.analyse(tokens, sentences, math["pauses"], speech is not None, labelled, thresholds),
                    {"metrics": {}, "learning_opportunities": []})
    meaning, thoughts = timer.run("semantic", lambda: semantic.analyse(tokens, llm), ({"strengths": []}, []))
    app_events = [e for e in store.events(learner) if e["attempt"] == attempt_id]
    rates = [a["speaking_rate"] for a in history if a.get("speaking_rate")]
    seen = timer.run("behaviour", lambda: behaviour.analyse(
        tokens, events, math["pauses"], speech, math["metrics"].get("speaking_rate", {}), sentences, rates,
        app_events, thresholds, transcript), {"observations": []})
    earlier = set(past.get("concept_ids", []))
    chances = [c for c in (llm or {}).get("concept_checks", []) if c["concept_id"] in earlier and c["had_opportunity"]]
    applied = sum(c["used_correctly"] for c in chances) / len(chances) if chances else None
    found = timer.run("patterns", lambda: patterns.recognise(
        math, mix, english, meaning, seen, events, sentences, tokens, config("pattern_weights"),
        config("normalisation"), thresholds, labelled, llm is not None, applied), None)

    cards = timer.run("feedback", lambda: feedback.cards(llm, tokens), feedback.cards(None, []))
    cards["hindi"] = (llm or {}).get("hindi") or {}
    chosen_practice, practice_debug = timer.run("practice", lambda: practice.choose(
        math, mix, english.get("vocabulary", {}), seen, events, sentences, tokens, thoughts, llm, cards, transcript,
        config("practice")), (None, {"detected": {}, "tried": []}))
    cards["practice"] = chosen_practice
    fix = cards.get("try_this")
    fix_concept = next((p["id"] for p in english["patterns"]
                        if fix and any(o["original"] == fix["original"] for o in p["occurrences"])), None)
    base = linguistic.lemmas(tokens) if tokens else {}
    english_lemmas = sorted({base.get(t["i"], t["key"]) for t in tokens if t["lang"] == "english" and not t["filler"]
                             and t["key"] not in linguistic.FUNCTION_WORDS})
    done = mix.get("metrics", {}).get("completed_english_thoughts") or {}
    current = {
        "id": attempt_id, "exercise": exercise, "created": record.setdefault("created_at", time.time()),
        "original_transcripts": {"sarvam": transcription["raw_sarvam_transcript"], "whisper": transcription["raw_whisper_transcript"]},
        "reconciled_transcript": transcription["reconciled_transcript"], "confirmed_transcript": confirmed_text,
        "speaking_rate": math["metrics"].get("speaking_rate", {}).get("value"),
        "speech_features": {k: v.get("value") for k, v in math["metrics"].items()},
        "patterns": [{"id": p["id"], "status": p["status"], "count": p["count"]} for p in english["patterns"]],
        "thoughts": thoughts, "indices": {k: v["value"] for k, v in (found or {}).get("learner_support_indices", {}).items()},
        "introduced_words": progression.introduced_words((llm or {}).get("one_fix")),
        "concept_checks": (llm or {}).get("concept_checks", []), "word_checks": (llm or {}).get("word_checks", []),
        "rethought": (llm or {}).get("rethought", []), "feedback": cards,
        "character": character, "tone": tone,
        "translated_transcript": " ".join(t["meaning"] for t in thoughts) or None,
        "corrected_transcript": cards.get("upgraded") or None,
        "hindi_parts": [{"hindi": t["original"], "english": t["meaning"]} for t in thoughts
                        if t.get("language") != "english" and guard.DEVANAGARI.search(t["original"])],
        "token_langs": [{"text": t["text"], "lang": t["lang"]} for t in tokens],
        "fix_concept": fix_concept, "english_lemmas": english_lemmas,
        "english_words": math.get("inputs", {}).get("E (English)"),
        "word_count": sum(1 for t in tokens if not t["filler"]),
        "completed_english": {k: done.get(k) for k in ("numerator", "denominator", "value")},
        "has_audio": record.get("wav") is not None,
    }
    current["speech_features"]["long_pauses"] = (
        sum(p["duration"] >= thresholds["long_pause_s"] for p in math["pauses"]) if speech is not None else None)
    current["patterns"] = [{"id": p["id"], "status": p["status"], "count": p["count"],
                            "occurrences": [{"original": o["original"], "suggested": o["suggested"]} for o in p["occurrences"]]}
                           for p in english["patterns"]]
    sim = similarity if similarity is not None else embedding_similarity
    usable_sim = sim if sim("test", "test") is not None else None
    progress_result = timer.run("comparison", lambda: compare.progress(history, current, thresholds["similarity_threshold"],
                                                                        usable_sim), None)
    if progress_result:
        cards["progress"] = {k: progress_result[k] for k in ("baseline", "attempt_number", "wins", "effort", "bigger_sentences")
                             if k in progress_result}
        cards["progress"].update({k: progress_result[k] for k in ("message", "message_hi") if k in progress_result})
    cards["segments"] = timer.run("segments", lambda: segments.build(cards), {})
    for problem in segments.check(cards.get("segments", {}), cards, transcript):
        guard_log.append({"target": "segments", "action": "flagged", "reason": problem})
    all_events = store.events(learner)
    extra = {"similarity": similarity} if similarity else {}
    progress = timer.run("progression", lambda: progression.compute(
        history, current, all_events, thresholds["similarity_threshold"], **extra), {})
    has_audio = record.get("wav") is not None
    seen_games = set(history[-1].get("game_findings", [])) if history else set()
    selection = timer.run("games", lambda: games.select(
        math, tokens, sentences, events, english["patterns"], thoughts, cards.get("bridge"), verbatim,
        current["indices"], seen_games, has_audio, meaning=meaning),
        {"level": "beginner", "ranked": [], "all": [], "skipped": [], "answer_check": {"understood": True, "reason": ""}})
    current["game_findings"] = [f["game"] for f in selection["all"]]
    store.save_attempt(attempt_id, learner, exercise, current, created=current["created"])
    invite, plan_log = timer.run("game_plan", lambda: games.after_attempt(
        store, learner, attempt_id, session, selection, current, transcript, has_audio), (None, []))
    for rec in (progress_result or {}).get("records", []):
        store.save_comparison(learner, attempt_id, rec["other"], rec["kind"], rec)
    first = history[0] if history else current
    then_now = {"then": {k: first.get(k) for k in ("id", "created", "confirmed_transcript", "reconciled_transcript",
                                                     "hindi_parts", "token_langs", "has_audio")},
                "now": {k: current.get(k) for k in ("id", "created", "confirmed_transcript", "reconciled_transcript",
                                                     "hindi_parts", "token_langs", "has_audio")}} if history else None

    limitations = ["Agreement between engines is not accuracy.", "Thresholds and weights are untested assumptions."]
    if llm is None:
        limitations.append("No language model result: grammar, meaning and language labels are unavailable.")
    if speech is None:
        limitations.append("No audio measurements for this attempt.")
    found = found or {}
    return {
        "recording_id": transcription["recording_id"], "attempt_id": attempt_id,
        "audio_metadata": {"has_audio": record.get("wav") is not None, "duration_s": duration},
        "transcription_metadata": {"cross_verified": transcription["cross_verified"],
                                   "agreement": transcription["agreement_statistics"],
                                   "disputed_fillers": disputed, "transcript_used": transcript,
                                   "providers": transcription["transcription_metadata"].get("providers")},
        "english_grammar_analysis": english, "mathematical_speech_analysis": math,
        "hindi_english_analysis": mix, "semantic_analysis": meaning, "thought_map": thoughts,
        "behavioural_observations": seen,
        "feature_vector": found.get("feature_vector", {}),
        "conditional_proportions": found.get("conditional_proportions", {}),
        "bayesian_estimates": found.get("bayesian_estimates", {}),
        "learner_support_indices": found.get("learner_support_indices", {}),
        "evidence_coverage": found.get("evidence_coverage", {}),
        "support_profile": found.get("support_profile", {}),
        "learning_progression": progress,
        "communication_strengths": meaning.get("strengths", []),
        "recommended_learning_opportunity": found.get("support_profile", {}).get("recommended_learning_opportunity"),
        "unavailable_features": found.get("unavailable_features", []),
        "limitations": limitations,
        "processing_times": timer.times,
        "module_errors": timer.errors,
        "feedback": cards,
        "llm": {"provider": chosen["provider"] if chosen else None, "runs": runs},
        "guard_log": guard_log,
        "tokens": [{k: t[k] for k in ("i", "text", "lang", "pos", "uncertain", "start_ms", "end_ms")} for t in tokens],
        "progress_comparison": {**(progress_result or {}), "then_vs_now": then_now},
        "practice_selection": {"chosen": (chosen_practice or {}).get("kind"), **practice_debug},
        "answer_check": selection.get("answer_check") or {"understood": True, "reason": ""},
        "games": {"invitation": invite, "level": selection["level"], "selected": selection["ranked"],
                  "all": selection["all"], "skipped": selection["skipped"], "plan": plan_log},
    }
