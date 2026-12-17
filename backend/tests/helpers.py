"""Stand-ins. They test the logic only, never real-world accuracy."""
import asyncio

import numpy as np

from backend import audio
from backend.analysis.orchestrator import analyse
from backend.app import text_transcription
from backend.llm.providers import LLMProvider
from backend.storage import Store
from backend.text import tokenize

HINDI = set("mera naam hai main se hoon woh mein kaam karta mujhe seekhni nahi aati bahut pasand khelna achha lagta".split())


def wav(ms=8000, level=3000):
    return audio.to_wav(np.full(ms * 16, level, dtype="<i2"))


def labels(text):
    out = []
    for i, word in enumerate(tokenize(text)):
        w = word.strip(".,?!").lower()
        lang = "hindi" if w in HINDI or any("\u0900" <= c <= "\u097f" for c in w) else "english"
        lang = {"priya": "proper", "jaipur": "proper"}.get(w, lang)
        out.append({"i": i, "lang": lang, "pos": "noun" if w in ("naam", "shop") else "verb" if w in ("karta", "seekhni", "खेलना") else "other"})
    return out


class FakeLLM(LLMProvider):
    """Returns whatever the test hands it."""
    name = "fake"

    def __init__(self, *replies):
        super().__init__(None, "fake-model")
        self.replies, self.calls = list(replies), []

    async def complete(self, msgs):
        import json
        self.calls.append(msgs)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)


def run(text, llm=None, speech=None, duration=None, store=None, learner="one", **options):
    """One attempt through the real pipeline."""
    llm = dict(llm or {})
    llm.setdefault("token_labels", labels(text))
    llm.setdefault("sentences", [{"start": 0, "end": max(0, len(tokenize(text)) - 1), "language": "english"}])
    record = {"transcription": text_transcription(text, "r"), "wav": None}
    if speech is not None:  # as if VAD had already run
        record.update(wav=b"cached", speech=speech, duration=duration)
    provider = options.pop("provider", None) or FakeLLM(llm)
    return asyncio.run(analyse(record, store or Store(":memory:"), learner, {"fake": provider}, **options))
