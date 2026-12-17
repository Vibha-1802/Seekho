"""LLMProvider.analyse() for Sarvam, Gemini and OpenAI-compatible hosts."""
import json
import os
import re
import time

from .prompt import messages
from .schema import Analysis


def parse(content):
    text = re.sub(r"^```(?:json)?|```$", "", (content or "").strip(), flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    return Analysis.model_validate(json.loads(text[start:end + 1]))


class LLMProvider:
    name = "base"

    def __init__(self, client, model):
        self.client, self.model = client, model

    async def complete(self, msgs):
        raise NotImplementedError

    async def analyse(self, transcript, nlp_evidence, extra=""):
        """Returns {analysis, json_valid_first_time, latency_ms}. Raises if both tries fail."""
        started = time.perf_counter()
        msgs = messages({**nlp_evidence, "transcript": transcript}, extra)
        content = await self.complete(msgs)
        first = True
        try:
            result = parse(content)
        except Exception as problem:
            first = False
            msgs += [{"role": "assistant", "content": content or ""},
                     {"role": "user", "content": f"That was not valid for the schema: {str(problem)[:400]}. Send only the corrected JSON."}]
            result = parse(await self.complete(msgs))
        return {"analysis": result, "json_valid_first_time": first,
                "latency_ms": round((time.perf_counter() - started) * 1000)}

    async def _post(self, url, headers, body):
        response = await self.client.post(url, headers=headers, json=body, timeout=60)
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text[:200]}")
        return response.json()


class OpenAICompatible(LLMProvider):
    def __init__(self, client, name, model, url, headers, extra):
        super().__init__(client, model)
        self.name, self.url, self.headers, self.extra = name, url, headers, extra

    async def complete(self, msgs):
        data = await self._post(self.url, self.headers, {
            "model": self.model, "messages": msgs, "temperature": 0.2, "max_tokens": 6000,
            "response_format": {"type": "json_object"}, **self.extra})
        return data["choices"][0]["message"]["content"]


class GeminiFlashProvider(LLMProvider):
    name = "gemini"

    def __init__(self, client, key, model):
        super().__init__(client, model)
        self.key = key

    async def complete(self, msgs):
        system, *rest = msgs
        data = await self._post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            {"x-goog-api-key": self.key},
            {"systemInstruction": {"parts": [{"text": system["content"]}]},
             "contents": [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]} for m in rest],
             "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}})
        return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])


def available(client, env=os.environ):
    """Configured providers, in fallback order."""
    found = {}
    sarvam = (env.get("SARVAM_API_KEY") or "").strip()
    if sarvam:
        headers = {"api-subscription-key": sarvam, "Authorization": f"Bearer {sarvam}"}
        url = "https://api.sarvam.ai/v1/chat/completions"
        found["sarvam"] = OpenAICompatible(client, "sarvam", env.get("SARVAM_LLM_MODEL") or "sarvam-105b", url,
                                           headers, {"reasoning_effort": None})
    if (env.get("GEMINI_API_KEY") or "").strip():
        found["gemini"] = GeminiFlashProvider(client, env["GEMINI_API_KEY"].strip(), env.get("GEMINI_MODEL") or "gemini-3.8-flash")
    if sarvam and env.get("SARVAM_30B_MODEL"):
        found["sarvam30b"] = OpenAICompatible(client, "sarvam30b", env["SARVAM_30B_MODEL"], url, headers, {"reasoning_effort": None})
    if env.get("GPTOSS_URL") and env.get("GPTOSS_API_KEY"):
        found["gptoss"] = OpenAICompatible(client, "gptoss", env.get("GPTOSS_MODEL") or "openai/gpt-oss-120b",
                                           env["GPTOSS_URL"], {"Authorization": f"Bearer {env['GPTOSS_API_KEY']}"}, {})
    return found


async def analyse_with_fallback(providers, choice, transcript, evidence, extra=""):
    """choice: a provider name, "auto" or "compare". Returns (result or None, runs)."""
    order = list(providers)
    if choice in providers:
        order.remove(choice)
        order.insert(0, choice)
    runs, chosen = [], None

    async def attempt(name):
        try:
            out = await providers[name].analyse(transcript, evidence, extra)
        except Exception as problem:
            return {"provider": name, "status": "failed", "error": str(problem)[:300]}, None
        return {"provider": name, "model": providers[name].model, "status": "ok", "latency_ms": out["latency_ms"],
                "json_valid_first_time": out["json_valid_first_time"],
                "output": out["analysis"].model_dump()}, {**out, "provider": name}

    if choice == "compare":
        import asyncio
        for run, out in await asyncio.gather(*(attempt(n) for n in order)):
            runs.append(run)
            chosen = chosen or out
    else:
        for name in order:
            run, out = await attempt(name)
            runs.append(run)
            if out:
                chosen = out
                break
    return chosen, runs
