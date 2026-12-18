"""Shared test helpers. No test touches the network: the LLM is always a fake."""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gtm_agent.llm import LLMResponse  # noqa: E402
from gtm_agent.schemas import ProductInput  # noqa: E402


class FakeLLM:
    """Returns queued responses per agent, in order; records every call it receives."""

    mode = "mock"
    model = "fake"

    def __init__(self, **queues):
        self.queues = defaultdict(list, {k: list(v) for k, v in queues.items()})
        self.calls: list[dict] = []

    def complete(self, *, agent, system, user, meta):
        self.calls.append({"agent": agent, "system": system, "user": user, "meta": dict(meta)})
        queue = self.queues[agent]
        if not queue:
            raise AssertionError(f"FakeLLM: no response queued for agent {agent!r}")
        item = queue.pop(0) if len(queue) > 1 else queue[0]  # last item repeats
        if isinstance(item, Exception):
            raise item
        text = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
        return LLMResponse(text=text, prompt_tokens=10, completion_tokens=20, latency_s=0.01)

    def count(self, agent: str) -> int:
        return sum(1 for c in self.calls if c["agent"] == agent)


def ad(lang, primary, headline="A fine headline", desc="A description", cta="SHOP_NOW"):
    return {"language": lang, "primary_text": primary, "headline": headline,
            "description": desc, "cta": cta}


CLEAN_ADS = {"variants": [
    ad("zh", "回收再生尼龍背包，容量二十公升，放得下手提電腦。", "由上班日走到週末", "三色可選"),
    ad("zh", "全開式主袋，收拾行李更方便，短途旅行一個就夠。", "說走就走", "三十日內可退換"),
    ad("en", "A 20-litre recycled nylon backpack with room for a 16-inch laptop."),
    ad("en", "Opens flat like a suitcase so packing takes seconds."),
]}

DIRTY_ADS = {"variants": [
    ad("zh", "一杯根治失眠，保證見效，讓你一覺到天亮。", "一夜好眠", "滿兩盒免運"),
    ad("zh", "洋甘菊與薰衣草，不含咖啡因，睡前十五分鐘的儀式。", "睡前一杯", "十五包裝"),
    ad("en", "The herbal tea that cures sleepless nights. Guaranteed."),
    ad("en", "Chamomile and lavender, caffeine-free, for your wind-down routine."),
]}

RESEARCH = {
    "product_summary": "A commuter backpack.",
    "target_markets": [{"market": "UK", "rationale": "Priced in GBP."}],
    "audiences": [{"name": "Commuters", "description": "Carry a laptop daily.",
                   "interests": ["commuting", "laptops"]}],
    "selling_points": ["20 litres", "Recycled nylon"],
    "positioning": "One bag from weekday to weekend.",
    "tone_of_voice": "Crisp and practical.",
    "campaign": {"objective": "Sales", "placements": ["Instagram feed"], "testing_plan": "A/B for a week."},
    "launch_steps": ["Install the pixel", "Upload the ads"],
    "assumptions": [],
}


def judge(brand=8, conv=8, comp=9, feedback=""):
    return {"brand_consistency": brand, "conversion_potential": conv, "compliance": comp,
            "brand_consistency_reason": "ok", "conversion_potential_reason": "ok",
            "compliance_reason": "ok", "rewrite_feedback": feedback}


NO_VIOLATIONS = {"violations": []}


@pytest.fixture
def product():
    return ProductInput(name="Test Pack", raw_text="A 20 litre backpack made of recycled nylon.")
