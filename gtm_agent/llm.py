"""LLM access: a tiny client protocol, the DeepSeek client, a disk cache and
`call_structured`, which turns "text from a model" into "a validated Pydantic object
or an exception".
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Protocol, Type, TypeVar

from pydantic import BaseModel, ValidationError

from .schemas import CallStat

T = TypeVar("T", bound=BaseModel)

DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-chat"


@dataclass
class LLMResponse:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0
    cached: bool = False


class LLMClient(Protocol):
    mode: str   # "mock" | "deepseek"
    model: str

    def complete(self, *, agent: str, system: str, user: str, meta: dict) -> LLMResponse: ...


class StructuredOutputError(RuntimeError):
    """The model failed to produce valid output within the retry budget."""


# ---------------------------------------------------------------- cache
class DiskCache:
    """Content-addressed cache: same model + same prompts => same stored answer.

    Useful for demos (re-running the same product costs nothing and returns
    instantly) and for iterating on downstream agents without re-paying for
    upstream ones. The key includes the full prompt, so editing a prompt or a
    rule automatically invalidates the entry.
    """

    DEFAULT_DIR = Path(__file__).resolve().parent.parent / ".cache"

    def __init__(self, directory: str | Path | None = None):
        self.dir = Path(directory) if directory else self.DEFAULT_DIR

    @staticmethod
    def key(model: str, system: str, user: str, temperature: float) -> str:
        blob = json.dumps([model, system, user, temperature], ensure_ascii=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def get(self, key: str) -> Optional[dict]:
        path = self.dir / f"{key}.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def set(self, key: str, value: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / f"{key}.json").write_text(
            json.dumps(value, ensure_ascii=False), encoding="utf-8"
        )


# ---------------------------------------------------------------- DeepSeek
class DeepSeekClient:
    """DeepSeek through its OpenAI-compatible endpoint, in JSON mode."""

    mode = "deepseek"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        cache: Optional[DiskCache] = None,
        temperature: float = 0.7,
        timeout_s: float = 90.0,
    ):
        from openai import OpenAI  # imported lazily so mock mode needs no network stack

        api_key = api_key or os.getenv("DEEPSEEK_API_KEY")
        if not api_key:
            raise ValueError("DEEPSEEK_API_KEY is not set")
        self.model = model or os.getenv("DEEPSEEK_MODEL") or DEFAULT_MODEL
        self.served_model = ""  # model name the API reports back (aliases may resolve to another id)
        self.temperature = temperature
        self.cache = cache
        self._client = OpenAI(
            api_key=api_key,
            base_url=base_url or os.getenv("DEEPSEEK_BASE_URL") or DEEPSEEK_BASE_URL,
            timeout=timeout_s,
            max_retries=2,  # transport-level retries (429/5xx), separate from schema retries
        )

    # Judges and reviewers should be as repeatable as the API allows.
    _AGENT_TEMPERATURE = {"guardrail": 0.0, "judge": 0.0, "research": 0.3}

    def complete(self, *, agent: str, system: str, user: str, meta: dict) -> LLMResponse:
        temperature = self._AGENT_TEMPERATURE.get(agent, self.temperature)
        key = DiskCache.key(self.model, system, user, temperature)
        if self.cache is not None:
            hit = self.cache.get(key)
            if hit is not None:
                return LLMResponse(text=hit["text"], cached=True)

        t0 = time.perf_counter()
        resp = self._client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=temperature,
            response_format={"type": "json_object"},
            max_tokens=4000,
        )
        latency = time.perf_counter() - t0
        text = resp.choices[0].message.content or ""
        self.served_model = getattr(resp, "model", "") or self.served_model
        usage = getattr(resp, "usage", None)
        out = LLMResponse(
            text=text,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
            latency_s=latency,
        )
        if self.cache is not None and text.strip():
            self.cache.set(key, {"text": text})
        return out


# ---------------------------------------------------------------- structured calls
_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def extract_json(text: str) -> str:
    """Strip Markdown fences / leading chatter around a JSON object."""
    m = _FENCE_RE.match(text or "")
    if m:
        text = m.group(1)
    text = (text or "").strip()
    if text and not text.startswith("{"):
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    return text


def schema_instruction(schema: Type[BaseModel]) -> str:
    return (
        "Respond with a single JSON object and nothing else. It must validate against "
        "this JSON Schema:\n" + json.dumps(schema.model_json_schema(), ensure_ascii=False)
    )


def _format_errors(err: ValidationError) -> str:
    lines = []
    for e in err.errors()[:8]:
        loc = ".".join(str(p) for p in e["loc"]) or "(root)"
        lines.append(f"- {loc}: {e['msg']}")
    return "\n".join(lines)


def call_structured(
    client: LLMClient,
    *,
    agent: str,
    system: str,
    user: str,
    schema: Type[T],
    meta: Optional[dict] = None,
    max_retries: int = 2,
    extra_check: Optional[Callable[[T], list[str]]] = None,
    stats: Optional[list[CallStat]] = None,
    on_retry: Optional[Callable[[int, str], None]] = None,
) -> T:
    """Call the model and validate its output; on failure, show it the errors and retry.

    `extra_check` holds business rules that JSON Schema cannot express (for
    example "at least two variants per language"); it returns error strings.
    Total attempts = 1 + max_retries. Raises StructuredOutputError afterwards.
    """
    meta = dict(meta or {})
    system_full = system + "\n\n" + schema_instruction(schema)
    attempt_user = user
    last_error = ""
    for attempt in range(1, max_retries + 2):
        meta["attempt"] = attempt
        resp = client.complete(agent=agent, system=system_full, user=attempt_user, meta=meta)
        stat = CallStat(
            agent=agent,
            round=int(meta.get("round", 0)),
            attempt=attempt,
            cached=resp.cached,
            latency_s=round(resp.latency_s, 3),
            prompt_tokens=resp.prompt_tokens,
            completion_tokens=resp.completion_tokens,
        )
        try:
            obj = schema.model_validate_json(extract_json(resp.text))
            problems = extra_check(obj) if extra_check else []
            if problems:
                last_error = "\n".join(f"- {p}" for p in problems)
            else:
                if stats is not None:
                    stats.append(stat)
                return obj
        except ValidationError as err:
            last_error = _format_errors(err)

        stat.valid = False
        stat.error = last_error[:500]
        if stats is not None:
            stats.append(stat)
        if on_retry and attempt <= max_retries:
            on_retry(attempt, last_error)
        # Feed the validation errors back. The original task stays first so the
        # correction cannot displace it.
        attempt_user = (
            user
            + "\n\nYour previous reply was rejected by the validator with these errors:\n"
            + last_error
            + "\nReturn the full corrected JSON object only."
        )
    raise StructuredOutputError(
        f"{agent}: output still invalid after {max_retries + 1} attempts:\n{last_error}"
    )
