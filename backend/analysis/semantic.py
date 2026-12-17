"""Module 4: what was communicated. Judgements come with evidence, never scores."""
from .tokens import span_info

FIELDS = ["intent", "relevance", "clarity", "communication_success", "coherence", "organisation"]


def analyse(tokens, llm):
    if llm is None:
        unavailable = {"value": None, "status": "unavailable", "reason": "no LLM result", "source": "llm_event"}
        return ({**{f: dict(unavailable) for f in FIELDS}, "topic_coverage": dict(unavailable), "strengths": []}, [])
    thoughts = []
    for t in llm.get("thoughts", []):
        info = span_info(tokens, t["original"])
        if info["token_span"] is None:
            continue  # only what was actually said
        thoughts.append({"id": len(thoughts), **t, **info, "uncertain": t["uncertain"] or info["uncertain"]})
    out = {f: ({**llm[f], "status": "ok", "source": "llm_event"} if llm.get(f) else
               {"value": None, "status": "unavailable", "reason": "not returned", "source": "llm_event"}) for f in FIELDS}
    out["topic_coverage"] = {"value": sorted({t["topic"] for t in thoughts}), "status": "ok",
                             "source": "thought map", "note": "What she talked about, not what is missing."}
    out["strengths"] = llm.get("strengths", [])
    return out, thoughts
