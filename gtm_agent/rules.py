"""Deterministic layer of the guardrail: regex rules loaded from policy_rules.yaml.

Why have this as well as an LLM reviewer?
- Regex rules are cheap, reproducible and unit-testable; the same text always
  gives the same verdict, which an LLM does not promise.
- The LLM reviewer catches context-dependent problems regex cannot see.
Neither layer is complete; see the Limitations section of the README.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from .schemas import AdSet, Audience, Violation

RULES_PATH = Path(__file__).parent / "data" / "policy_rules.yaml"


@dataclass(frozen=True)
class Rule:
    id: str
    name: str
    severity: str
    description: str
    suggestion: str
    applies_to: str = "ad"
    name_zh: str = ""
    suggestion_zh: str = ""
    patterns: tuple[re.Pattern, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class RuleBook:
    disclaimer: str
    rules: tuple[Rule, ...]

    @property
    def ad_rules(self) -> tuple[Rule, ...]:
        return tuple(r for r in self.rules if r.applies_to == "ad")

    @property
    def audience_rules(self) -> tuple[Rule, ...]:
        return tuple(r for r in self.rules if r.applies_to == "audience")

    def get(self, rule_id: str) -> Rule | None:
        return next((r for r in self.rules if r.id == rule_id), None)

    def for_prompt(self) -> str:
        """Rule list given to the LLM reviewer (no regexes: it should judge meaning)."""
        return "\n".join(
            f"- {r.id} (severity: {r.severity}): {r.name}. {' '.join(r.description.split())}"
            for r in self.ad_rules
        )


def load_rules(path: Path | str = RULES_PATH) -> RuleBook:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    rules = []
    for item in raw["rules"]:
        pats = []
        for lang in ("zh", "en"):
            for p in (item.get("patterns") or {}).get(lang, []):
                pats.append(re.compile(p, re.IGNORECASE))
        rules.append(
            Rule(
                id=item["id"],
                name=item["name"],
                severity=item["severity"],
                description=item["description"],
                suggestion=item["suggestion"],
                applies_to=item.get("applies_to", "ad"),
                name_zh=item.get("name_zh", ""),
                suggestion_zh=item.get("suggestion_zh", ""),
                patterns=tuple(pats),
            )
        )
    return RuleBook(disclaimer=raw.get("disclaimer", ""), rules=tuple(rules))


@lru_cache(maxsize=1)
def default_rules() -> RuleBook:
    return load_rules()


def check_text(text: str, rules: tuple[Rule, ...]) -> list[tuple[Rule, str]]:
    """Return (rule, matched excerpt) pairs. At most one hit per rule per text."""
    hits = []
    for rule in rules:
        for pat in rule.patterns:
            m = pat.search(text)
            if m:
                hits.append((rule, m.group(0)))
                break
    return hits


def check_ads(ads: AdSet, book: RuleBook | None = None, language: str = "zh-Hant") -> list[Violation]:
    """Run the regex rules over every variant. `language` only affects the wording of the notes."""
    book = book or default_rules()
    zh = language != "en"
    out: list[Violation] = []
    for v in ads.variants:
        text = "\n".join([v.primary_text, v.headline, v.description])
        for rule, excerpt in check_text(text, book.ad_rules):
            out.append(
                Violation(
                    variant_id=v.id,
                    rule_id=rule.id,
                    severity=rule.severity,
                    excerpt=excerpt,
                    explanation=(f"符合規則「{rule.name_zh}」的關鍵字句。" if zh and rule.name_zh
                                 else f"Matched rule '{rule.name}'."),
                    suggestion=rule.suggestion_zh if zh and rule.suggestion_zh else rule.suggestion,
                    source="rule",
                )
            )
    return out


def check_audiences(
    audiences: list[Audience], book: RuleBook | None = None, language: str = "zh-Hant"
) -> list[str]:
    """Advisory warnings when an audience looks defined by a sensitive attribute."""
    book = book or default_rules()
    zh = language != "en"
    warnings = []
    for a in audiences:
        text = " ".join([a.name, a.description, " ".join(a.interests)])
        for rule, excerpt in check_text(text, book.audience_rules):
            if zh and rule.suggestion_zh:
                warnings.append(f"[{rule.id}] 受眾「{a.name}」提及「{excerpt}」。{rule.suggestion_zh}")
            else:
                warnings.append(f"[{rule.id}] Audience '{a.name}' mentions '{excerpt}'. {rule.suggestion}")
    return warnings
