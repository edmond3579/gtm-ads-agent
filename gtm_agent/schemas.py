"""Pydantic models: every agent's output is validated against one of these.

Keeping the contract in one file is deliberate: the prompts embed the JSON
Schema generated from these classes, so the prompt and the validator can
never drift apart.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Call-to-action values follow the enum names used by Meta's Marketing API.
CTA = Literal[
    "SHOP_NOW",
    "LEARN_MORE",
    "SIGN_UP",
    "GET_OFFER",
    "ORDER_NOW",
    "CONTACT_US",
    "SUBSCRIBE",
    "BOOK_NOW",
]

Severity = Literal["high", "medium", "low"]
Language = Literal["zh", "en"]

# Hard upper bounds used for validation. They are intentionally looser than
# the lengths Meta recommends for display; check Meta's current ad specs
# before launch. The point here is to reject runaway output, not to be the spec.
MAX_PRIMARY_TEXT = 500
MAX_HEADLINE = 60
MAX_DESCRIPTION = 80


class _Strict(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


# ---------- input ----------
class ProductInput(_Strict):
    name: str = Field(min_length=1, max_length=200)
    raw_text: str = Field(min_length=10, description="Untrusted product data")
    source_url: Optional[str] = None
    market_hint: Optional[str] = Field(
        default=None, description="Optional target market hint typed by the user"
    )
    sample_id: Optional[str] = None


# ---------- research agent ----------
class TargetMarket(_Strict):
    market: str = Field(min_length=1)
    rationale: str = Field(min_length=1)


class Audience(_Strict):
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    interests: list[str] = Field(min_length=1)


class CampaignRecommendation(_Strict):
    objective: str = Field(min_length=1)
    placements: list[str] = Field(min_length=1)
    testing_plan: str = Field(min_length=1)


class MarketResearch(_Strict):
    product_summary: str = Field(min_length=1)
    target_markets: list[TargetMarket] = Field(min_length=1, max_length=5)
    audiences: list[Audience] = Field(min_length=1, max_length=5)
    selling_points: list[str] = Field(min_length=2, max_length=8)
    positioning: str = Field(min_length=1)
    tone_of_voice: str = Field(min_length=1)
    campaign: CampaignRecommendation
    launch_steps: list[str] = Field(min_length=2, max_length=10)
    assumptions: list[str] = Field(
        default_factory=list,
        description="What the model assumed because the product data did not say",
    )


# ---------- copywriter agent ----------
class AdVariant(_Strict):
    id: str = Field(default="", description="e.g. zh-1, en-2 (normalised by the pipeline)")
    language: Language
    primary_text: str = Field(min_length=10, max_length=MAX_PRIMARY_TEXT)
    headline: str = Field(min_length=2, max_length=MAX_HEADLINE)
    description: str = Field(min_length=2, max_length=MAX_DESCRIPTION)
    cta: CTA


class AdSet(_Strict):
    variants: list[AdVariant] = Field(min_length=2)


# ---------- guardrail agent ----------
class Violation(_Strict):
    variant_id: str
    rule_id: str
    severity: Severity
    excerpt: str = Field(description="The exact offending text")
    explanation: str
    suggestion: str
    source: Literal["rule", "llm"] = "llm"


class GuardrailLLMReport(_Strict):
    """What the LLM reviewer returns. `source` is set by our code, not the model."""

    violations: list[Violation] = Field(default_factory=list)


class GuardrailReport(_Strict):
    violations: list[Violation] = Field(default_factory=list)
    blocked: bool = False

    @property
    def blocking(self) -> list[Violation]:
        return [v for v in self.violations if v.severity in ("high", "medium")]


# ---------- judge ----------
class JudgeScore(_Strict):
    brand_consistency: int = Field(ge=1, le=10)
    conversion_potential: int = Field(
        ge=1,
        le=10,
        description="LLM judge's opinion of persuasiveness. NOT a predicted conversion rate.",
    )
    compliance: int = Field(ge=1, le=10, description="10 = no compliance risk seen")
    brand_consistency_reason: str = Field(min_length=1)
    conversion_potential_reason: str = Field(min_length=1)
    compliance_reason: str = Field(min_length=1)
    rewrite_feedback: str = Field(
        default="", description="Concrete instructions for the copywriter if a rewrite is needed"
    )

    @field_validator("brand_consistency", "conversion_potential", "compliance", mode="before")
    @classmethod
    def _coerce_score(cls, v):
        # Models sometimes return 8.0 or "8"; accept those, reject 8.5.
        if isinstance(v, str) and v.strip().isdigit():
            return int(v.strip())
        if isinstance(v, float) and v.is_integer():
            return int(v)
        return v

    def as_dict(self) -> dict[str, int]:
        return {
            "brand_consistency": self.brand_consistency,
            "conversion_potential": self.conversion_potential,
            "compliance": self.compliance,
        }


# ---------- pipeline records ----------
class RoundRecord(_Strict):
    round: int
    ads: AdSet
    guardrail: GuardrailReport
    judge: JudgeScore
    passed: bool
    reasons: list[str] = Field(
        default_factory=list, description="Why this round did not pass (empty if it passed)"
    )


class CallStat(_Strict):
    agent: str
    round: int = 0
    attempt: int = 1
    valid: bool = True
    cached: bool = False
    latency_s: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    error: str = ""


class RunMeta(_Strict):
    mode: Literal["mock", "deepseek"]
    model: str
    threshold: int
    max_rewrites: int
    started_at: str
    wall_time_s: float = 0.0
    stress_test: bool = False
    calls: list[CallStat] = Field(default_factory=list)
    injection_flags: list[str] = Field(default_factory=list)
    audience_warnings: list[str] = Field(default_factory=list)


class GTMPlan(_Strict):
    product: ProductInput
    research: MarketResearch
    rounds: list[RoundRecord]
    final_ads: AdSet
    final_passed: bool
    meta: RunMeta
