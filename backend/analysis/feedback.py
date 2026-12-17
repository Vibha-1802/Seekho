"""Plain card data. The app gives it the character's voice with getFeedback()."""
from .tokens import lexical

DEFAULT_STRENGTH = "You spoke up and shared your own ideas."
DEFAULT_NEXT = "Say the same answer once more, a little slower."
DEFAULT_NEXT_SIMPLE = "Say it one more time."


def cards(llm, tokens):
    if not lexical(tokens):
        return {"source": "none", "strength": "You gave it a try.", "bridge": None, "try_this": None,
                "upgraded": "", "next_step": "Try speaking once more, close to the phone.", "next_step_simple": "Try once more."}
    llm = llm or {}
    fix = llm.get("one_fix")
    return {
        "source": "llm" if llm else "basic",
        "strength": llm.get("strength_line") or DEFAULT_STRENGTH,
        "bridge": llm.get("bridge"),
        "try_this": fix and {k: fix.get(k, "") for k in ("original", "suggested", "why", "why_simple")},
        "upgraded": llm.get("upgraded_answer", ""),
        "next_step": llm.get("next_step") or DEFAULT_NEXT,
        "next_step_simple": llm.get("next_step_simple") or DEFAULT_NEXT_SIMPLE,
    }
